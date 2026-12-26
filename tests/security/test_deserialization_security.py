"""Global AST security scanner for unsafe deserialization across all ``kadi/`` production code.

Enforces ADR-0008 and T11 security guarantees: zero ``pickle``, ``shelve``,
``marshal``, ``dill``, ``cloudpickle``, ``joblib.load``, ``pandas.read_pickle``,
``to_pickle``, or ``numpy.load(..., allow_pickle=True)`` anywhere under ``kadi/``,
and verifies that legacy ``kadi.kidas`` is completely absent.
"""

from __future__ import annotations

import ast
import importlib.util
from dataclasses import dataclass
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[2]
_KADI_ROOT = _REPO_ROOT / "kadi"

_FORBIDDEN_MODULES: frozenset[str] = frozenset(
    {"pickle", "_pickle", "cPickle", "shelve", "marshal", "dill", "cloudpickle"}
)
_FORBIDDEN_ATTR_CALLS: dict[str, frozenset[str]] = {
    "pickle": frozenset({"load", "loads", "dump", "dumps", "Unpickler"}),
    "_pickle": frozenset({"load", "loads", "dump", "dumps", "Unpickler"}),
    "shelve": frozenset({"open", "DbfilenameShelf", "Shelf"}),
    "marshal": frozenset({"load", "loads", "dump", "dumps"}),
    "dill": frozenset({"load", "loads", "dump", "dumps"}),
    "cloudpickle": frozenset({"load", "loads", "dump", "dumps"}),
    "joblib": frozenset({"load"}),
    "pandas": frozenset({"read_pickle"}),
}
_FORBIDDEN_METHOD_NAMES: frozenset[str] = frozenset({"read_pickle", "to_pickle"})


@dataclass(frozen=True, slots=True)
class DeserializationViolation:
    """Single AST finding reported by :func:`scan_source_for_unsafe_deserialization`."""

    path: str
    lineno: int
    symbol: str
    rule: str

    def format_message(self) -> str:
        """Format violation with path, line, symbol, and rule name."""
        return f"{self.path}:{self.lineno}: [{self.rule}] {self.symbol}"


def _resolve_dotted_name(node: ast.expr) -> tuple[str, ...] | None:
    """Resolve nested ``ast.Attribute`` / ``ast.Name`` into dotted path segments."""
    if isinstance(node, ast.Name):
        return (node.id,)
    if isinstance(node, ast.Attribute):
        parent = _resolve_dotted_name(node.value)
        if parent is not None:
            return (*parent, node.attr)
    return None


def _has_allow_pickle_true(call: ast.Call) -> bool:
    """Return ``True`` if ``call`` passes ``allow_pickle=True`` (or truthy literal)."""
    for kw in call.keywords:
        if kw.arg == "allow_pickle" and isinstance(kw.value, ast.Constant):
            return bool(kw.value.value)
    return False


def _collect_imports(
    tree: ast.AST,
    *,
    path_label: str,
) -> tuple[dict[str, str], dict[str, tuple[str, str]], list[DeserializationViolation]]:
    """Collect module/symbol aliases and flag forbidden imports."""
    module_aliases: dict[str, str] = {}
    symbol_aliases: dict[str, tuple[str, str]] = {}
    violations: list[DeserializationViolation] = []

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                bound = alias.asname or root
                module_aliases[bound] = root
                if root in _FORBIDDEN_MODULES:
                    violations.append(
                        DeserializationViolation(
                            path=path_label,
                            lineno=node.lineno,
                            symbol=alias.name,
                            rule="forbidden-deserialization-import",
                        )
                    )
        elif isinstance(node, ast.ImportFrom) and node.module:
            root = node.module.split(".")[0]
            if root in _FORBIDDEN_MODULES:
                violations.append(
                    DeserializationViolation(
                        path=path_label,
                        lineno=node.lineno,
                        symbol=node.module,
                        rule="forbidden-deserialization-import",
                    )
                )
            for alias in node.names:
                if alias.name == "*":
                    continue
                bound = alias.asname or alias.name
                symbol_aliases[bound] = (root, alias.name)
                if (
                    root in _FORBIDDEN_ATTR_CALLS
                    and alias.name in _FORBIDDEN_ATTR_CALLS[root]
                ):
                    violations.append(
                        DeserializationViolation(
                            path=path_label,
                            lineno=node.lineno,
                            symbol=f"{root}.{alias.name}",
                            rule="forbidden-deserialization-import",
                        )
                    )

    return (module_aliases, symbol_aliases, violations)


def _check_call_node(
    node: ast.Call,
    *,
    path_label: str,
    module_aliases: dict[str, str],
    symbol_aliases: dict[str, tuple[str, str]],
) -> list[DeserializationViolation]:
    """Inspect one ``ast.Call`` node for forbidden deserialization primitives."""
    found: list[DeserializationViolation] = []
    parts = _resolve_dotted_name(node.func)
    if parts is None:
        return found

    if len(parts) == 1:
        bound_name = parts[0]
        origin = symbol_aliases.get(bound_name)
        if origin is not None:
            mod_root, orig_attr = origin
            if (
                mod_root in _FORBIDDEN_ATTR_CALLS
                and orig_attr in _FORBIDDEN_ATTR_CALLS[mod_root]
            ):
                found.append(
                    DeserializationViolation(
                        path=path_label,
                        lineno=node.lineno,
                        symbol=f"{bound_name} (-> {mod_root}.{orig_attr})",
                        rule="forbidden-deserialization-call",
                    )
                )
            elif (
                mod_root == "numpy"
                and orig_attr == "load"
                and _has_allow_pickle_true(node)
            ):
                found.append(
                    DeserializationViolation(
                        path=path_label,
                        lineno=node.lineno,
                        symbol=f"{bound_name}(allow_pickle=True)",
                        rule="forbidden-numpy-allow-pickle",
                    )
                )
        return found

    head, attr = parts[0], parts[-1]
    resolved_mod = module_aliases.get(head, head)
    if (
        resolved_mod in _FORBIDDEN_ATTR_CALLS
        and attr in _FORBIDDEN_ATTR_CALLS[resolved_mod]
    ):
        found.append(
            DeserializationViolation(
                path=path_label,
                lineno=node.lineno,
                symbol=".".join(parts),
                rule="forbidden-deserialization-call",
            )
        )
    elif resolved_mod == "numpy" and attr == "load" and _has_allow_pickle_true(node):
        found.append(
            DeserializationViolation(
                path=path_label,
                lineno=node.lineno,
                symbol=f"{'.'.join(parts)}(allow_pickle=True)",
                rule="forbidden-numpy-allow-pickle",
            )
        )
    elif attr in _FORBIDDEN_METHOD_NAMES:
        found.append(
            DeserializationViolation(
                path=path_label,
                lineno=node.lineno,
                symbol=".".join(parts),
                rule="forbidden-pandas-pickle-method",
            )
        )
    return found


def scan_source_for_unsafe_deserialization(
    source: str,
    *,
    path_label: str = "<memory>",
) -> list[DeserializationViolation]:
    """Parse ``source`` via AST and return all unsafe deserialization violations."""
    tree = ast.parse(source, filename=path_label)
    module_aliases, symbol_aliases, violations = _collect_imports(
        tree,
        path_label=path_label,
    )
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            violations.extend(
                _check_call_node(
                    node,
                    path_label=path_label,
                    module_aliases=module_aliases,
                    symbol_aliases=symbol_aliases,
                )
            )
    return violations


def scan_directory_for_unsafe_deserialization(
    root: Path,
) -> list[DeserializationViolation]:
    """Scan every ``*.py`` file recursively under ``root`` without importing them."""
    all_violations: list[DeserializationViolation] = []
    for py_file in sorted(root.rglob("*.py")):
        rel = (
            str(py_file.relative_to(root.parent))
            if root.parent in py_file.parents
            else str(py_file)
        )
        all_violations.extend(
            scan_source_for_unsafe_deserialization(
                py_file.read_text(encoding="utf-8"),
                path_label=rel,
            )
        )
    return all_violations


# ---------------------------------------------------------------------------
# Blocking production scan across ALL kadi/**/*.py files
# ---------------------------------------------------------------------------


@pytest.mark.security
@pytest.mark.requirement("CC-05")
def test_all_production_kadi_files_contain_zero_unsafe_deserialization() -> None:
    """Every production Python file under ``kadi/`` is free of pickle/unsafe deserializers."""
    py_files = sorted(_KADI_ROOT.rglob("*.py"))
    assert len(py_files) > 0
    violations = scan_directory_for_unsafe_deserialization(_KADI_ROOT)
    assert violations == [], "Unsafe deserialization detected:\n" + "\n".join(
        v.format_message() for v in violations
    )


@pytest.mark.security
@pytest.mark.requirement("CC-05")
def test_legacy_kadi_kidas_package_is_completely_removed() -> None:
    """Legacy ``kadi.kidas`` directory and importable package must not exist."""
    assert not (_KADI_ROOT / "kidas").exists()
    assert importlib.util.find_spec("kadi.kidas") is None
    with pytest.raises(ModuleNotFoundError):
        __import__("kadi.kidas")


# ---------------------------------------------------------------------------
# Scanner positive tests (must flag unsafe variants)
# ---------------------------------------------------------------------------


@pytest.mark.security
@pytest.mark.parametrize(
    ("label", "snippet", "expected_rule"),
    [
        ("direct_import_pickle", "import pickle\n", "forbidden-deserialization-import"),
        (
            "from_import_pickle_alias",
            "from pickle import loads as decode\ndecode(b'x')\n",
            "forbidden-deserialization-call",
        ),
        (
            "aliased_module_pickle_call",
            "import pickle as p\np.loads(b'x')\n",
            "forbidden-deserialization-call",
        ),
        (
            "shelve_open",
            "import shelve as sh\nsh.open('db')\n",
            "forbidden-deserialization-call",
        ),
        (
            "marshal_loads",
            "import marshal\nmarshal.loads(b'x')\n",
            "forbidden-deserialization-call",
        ),
        (
            "dill_import",
            "import dill\ndill.loads(b'x')\n",
            "forbidden-deserialization-import",
        ),
        (
            "cloudpickle_import",
            "import cloudpickle as cp\ncp.dumps(1)\n",
            "forbidden-deserialization-import",
        ),
        (
            "joblib_load_alias",
            "from joblib import load as jload\njload('model.bin')\n",
            "forbidden-deserialization-call",
        ),
        (
            "pandas_read_pickle",
            "import pandas as pd\npd.read_pickle('f.pkl')\n",
            "forbidden-deserialization-call",
        ),
        (
            "dataframe_to_pickle",
            "def f(df):\n    df.to_pickle('f.pkl')\n",
            "forbidden-pandas-pickle-method",
        ),
        (
            "numpy_allow_pickle_true",
            "import numpy as np\nnp.load('a.npy', allow_pickle=True)\n",
            "forbidden-numpy-allow-pickle",
        ),
        (
            "numpy_aliased_load_allow_pickle_true",
            "from numpy import load as npload\nnpload('a.npy', allow_pickle=True)\n",
            "forbidden-numpy-allow-pickle",
        ),
    ],
)
def test_scanner_detects_unsafe_deserialization_patterns(
    label: str,
    snippet: str,
    expected_rule: str,
) -> None:
    """Scanner flags direct, aliased, and third-party unsafe deserialization calls."""
    violations = scan_source_for_unsafe_deserialization(
        snippet,
        path_label=f"virtual/{label}.py",
    )
    assert violations, f"Expected violation for {label}"
    rules = {v.rule for v in violations}
    assert expected_rule in rules
    assert all(f"virtual/{label}.py:" in v.format_message() for v in violations)


@pytest.mark.security
def test_scanner_recursively_scans_nested_subpackages(tmp_path: Path) -> None:
    """New files added inside nested subpackages are automatically scanned."""
    pkg = tmp_path / "kadi" / "future_subpkg"
    pkg.mkdir(parents=True)
    bad_file = pkg / "nested.py"
    bad_file.write_text(
        "import pickle as pk\npk.load(open('x', 'rb'))\n", encoding="utf-8"
    )

    violations = scan_directory_for_unsafe_deserialization(tmp_path / "kadi")
    assert len(violations) >= 2
    assert any("future_subpkg/nested.py" in v.path for v in violations)


# ---------------------------------------------------------------------------
# Scanner negative tests (must NOT flag safe patterns or documentation)
# ---------------------------------------------------------------------------


@pytest.mark.security
def test_scanner_allows_docstrings_comments_json_arrow_and_safe_numpy() -> None:
    """Comments, docstrings, JSON, Arrow IPC, and numpy.load(allow_pickle=False) pass cleanly."""
    safe_source = '''"""Module using JSON and Arrow IPC without pickle or shelve."""

import json
import numpy as np
import pandas as pd


def load_safe(path: str) -> object:
    # Never use pickle.loads or pandas.read_pickle here.
    data = json.loads('{"pickle": "comment_only"}')
    arr = np.load(path, allow_pickle=False)
    df = pd.DataFrame({"a": [1, 2]})
    _ = df.to_json(orient="table")
    return (data, arr)
'''
    violations = scan_source_for_unsafe_deserialization(
        safe_source,
        path_label="virtual/safe.py",
    )
    assert violations == []
