"""Global AST security scanner for unsafe deserialization across all ``kadi/`` production code.

Enforces ADR-0008 and T11 security guarantees: zero ``pickle``, ``shelve``,
``marshal``, ``dill``, ``cloudpickle``, ``joblib.load``, ``pandas.read_pickle``,
``to_pickle``, dynamic imports of forbidden modules (``__import__`` /
``importlib.import_module``), or unsafe ``numpy.load(..., allow_pickle=...)``
anywhere under ``kadi/``, and verifies that legacy ``kadi.kidas`` is completely
absent.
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
_FORBIDDEN_DYNAMIC_MODULES: frozenset[str] = _FORBIDDEN_MODULES | {"joblib"}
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


@dataclass(slots=True)
class _ScanBindings:
    """Static symbol and alias table collected from a single module AST."""

    module_aliases: dict[str, str]
    symbol_aliases: dict[str, tuple[str, str]]
    string_constants: dict[str, str]


def _resolve_dotted_name(node: ast.expr) -> tuple[str, ...] | None:
    """Resolve nested ``ast.Attribute`` / ``ast.Name`` into dotted path segments."""
    if isinstance(node, ast.Name):
        return (node.id,)
    if isinstance(node, ast.Attribute):
        parent = _resolve_dotted_name(node.value)
        if parent is not None:
            return (*parent, node.attr)
    return None


def _resolve_static_string(
    node: ast.expr,
    string_constants: dict[str, str],
) -> str | None:
    """Resolve a static string literal, simple concatenation, or constant variable."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Name):
        return string_constants.get(node.id)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left = _resolve_static_string(node.left, string_constants)
        right = _resolve_static_string(node.right, string_constants)
        if left is not None and right is not None:
            return left + right
    return None


def _has_unsafe_allow_pickle(call: ast.Call) -> bool:
    """Return ``True`` if ``numpy.load`` uses non-False ``allow_pickle`` or ``**kwargs``."""
    for kw in call.keywords:
        if kw.arg is None:
            return True
        if kw.arg == "allow_pickle":
            is_explicit_false = (
                isinstance(kw.value, ast.Constant) and kw.value.value is False
            )
            if not is_explicit_false:
                return True
    return False


def _is_builtin_dunder_import(
    parts: tuple[str, ...],
    bindings: _ScanBindings,
) -> bool:
    """Return ``True`` if ``parts`` refers to ``__import__`` (direct or aliased)."""
    if parts == ("__import__",):
        return True
    if len(parts) == 1:
        origin = bindings.symbol_aliases.get(parts[0])
        return origin == ("builtins", "__import__")
    head, attr = parts[0], parts[-1]
    resolved_mod = bindings.module_aliases.get(head, head)
    return resolved_mod == "builtins" and attr == "__import__"


def _is_importlib_import_module(
    parts: tuple[str, ...],
    bindings: _ScanBindings,
) -> bool:
    """Return ``True`` if ``parts`` refers to ``importlib.import_module`` (direct or aliased)."""
    if len(parts) == 1:
        origin = bindings.symbol_aliases.get(parts[0])
        return origin == ("importlib", "import_module")
    head, attr = parts[0], parts[-1]
    resolved_mod = bindings.module_aliases.get(head, head)
    return resolved_mod == "importlib" and attr == "import_module"


def _extract_dynamic_import_target(
    call: ast.Call,
    bindings: _ScanBindings,
) -> str | None:
    """Extract statically resolvable target module name from a dynamic import call."""
    if call.args:
        return _resolve_static_string(call.args[0], bindings.string_constants)
    for kw in call.keywords:
        if kw.arg == "name":
            return _resolve_static_string(kw.value, bindings.string_constants)
    return None


def _collect_bindings(
    tree: ast.AST,
    *,
    path_label: str,
) -> tuple[_ScanBindings, list[DeserializationViolation]]:
    """Collect module, symbol, and constant aliases and flag forbidden static imports."""
    bindings = _ScanBindings(
        module_aliases={},
        symbol_aliases={},
        string_constants={},
    )
    violations: list[DeserializationViolation] = []

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                bound = alias.asname or root
                bindings.module_aliases[bound] = root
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
                bindings.symbol_aliases[bound] = (root, alias.name)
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

    # Second pass: track simple local constant strings, callable aliases, and
    # dynamic module assignments (e.g. ``loader = importlib.import_module("pandas")``).
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            target = node.targets[0]
            if not isinstance(target, ast.Name):
                continue
            val_str = _resolve_static_string(node.value, bindings.string_constants)
            if val_str is not None:
                bindings.string_constants[target.id] = val_str
                continue
            parts = _resolve_dotted_name(node.value)
            if parts is not None:
                if _is_builtin_dunder_import(parts, bindings):
                    bindings.symbol_aliases[target.id] = ("builtins", "__import__")
                elif _is_importlib_import_module(parts, bindings):
                    bindings.symbol_aliases[target.id] = ("importlib", "import_module")
                continue
            if isinstance(node.value, ast.Call):
                call_parts = _resolve_dotted_name(node.value.func)
                if call_parts is not None and (
                    _is_builtin_dunder_import(call_parts, bindings)
                    or _is_importlib_import_module(call_parts, bindings)
                ):
                    mod_target = _extract_dynamic_import_target(node.value, bindings)
                    if mod_target is not None:
                        bindings.module_aliases[target.id] = mod_target.split(".")[0]

    return (bindings, violations)


def _check_call_node(
    node: ast.Call,
    *,
    path_label: str,
    bindings: _ScanBindings,
) -> list[DeserializationViolation]:
    """Inspect one ``ast.Call`` node for forbidden deserialization or dynamic imports."""
    found: list[DeserializationViolation] = []
    parts = _resolve_dotted_name(node.func)
    if parts is None:
        return found

    if _is_builtin_dunder_import(parts, bindings):
        target_mod = _extract_dynamic_import_target(node, bindings) or "<dynamic>"
        found.append(
            DeserializationViolation(
                path=path_label,
                lineno=node.lineno,
                symbol=f"{'.'.join(parts)}({target_mod!r})",
                rule="forbidden-builtin-dynamic-import",
            )
        )
        return found

    if _is_importlib_import_module(parts, bindings):
        target_mod = _extract_dynamic_import_target(node, bindings)
        if target_mod is not None:
            root = target_mod.split(".")[0]
            if root in _FORBIDDEN_DYNAMIC_MODULES:
                found.append(
                    DeserializationViolation(
                        path=path_label,
                        lineno=node.lineno,
                        symbol=f"{'.'.join(parts)}({target_mod!r})",
                        rule="forbidden-dynamic-import",
                    )
                )
        return found

    if len(parts) == 1:
        bound_name = parts[0]
        origin = bindings.symbol_aliases.get(bound_name)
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
                and _has_unsafe_allow_pickle(node)
            ):
                found.append(
                    DeserializationViolation(
                        path=path_label,
                        lineno=node.lineno,
                        symbol=f"{bound_name}(allow_pickle=...)",
                        rule="forbidden-numpy-allow-pickle",
                    )
                )
        return found

    head, attr = parts[0], parts[-1]
    resolved_mod = bindings.module_aliases.get(head, head)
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
    elif resolved_mod == "numpy" and attr == "load" and _has_unsafe_allow_pickle(node):
        found.append(
            DeserializationViolation(
                path=path_label,
                lineno=node.lineno,
                symbol=f"{'.'.join(parts)}(allow_pickle=...)",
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
    bindings, violations = _collect_bindings(
        tree,
        path_label=path_label,
    )
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            violations.extend(
                _check_call_node(
                    node,
                    path_label=path_label,
                    bindings=bindings,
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
        (
            "direct_import_pickle",
            "import pickle\n",
            "forbidden-deserialization-import",
        ),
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
        (
            "numpy_allow_pickle_runtime_variable",
            "import numpy as np\ndef f(p, runtime_flag):\n    return np.load(p, allow_pickle=runtime_flag)\n",
            "forbidden-numpy-allow-pickle",
        ),
        (
            "numpy_allow_pickle_kwargs_unpack",
            "import numpy as np\ndef f(p, opts):\n    return np.load(p, **opts)\n",
            "forbidden-numpy-allow-pickle",
        ),
        (
            "dunder_import_pickle",
            "def decode(blob):\n    loader = __import__('pickle')\n    return loader.loads(blob)\n",
            "forbidden-builtin-dynamic-import",
        ),
        (
            "dunder_import_aliased",
            "import builtins as b\nimp = b.__import__\nimp('pickle')\n",
            "forbidden-builtin-dynamic-import",
        ),
        (
            "importlib_import_module_pickle",
            "import importlib\ndef decode(blob):\n    loader = importlib.import_module('pickle')\n    return loader.loads(blob)\n",
            "forbidden-dynamic-import",
        ),
        (
            "importlib_import_module_aliased_and_const",
            "from importlib import import_module as im\nMOD = 'pic' + 'kle'\nloader = im(MOD)\n",
            "forbidden-dynamic-import",
        ),
        (
            "importlib_dynamic_pandas_read_pickle",
            "import importlib\npd_mod = importlib.import_module('pandas')\npd_mod.read_pickle('f.pkl')\n",
            "forbidden-deserialization-call",
        ),
    ],
)
def test_scanner_detects_unsafe_deserialization_patterns(
    label: str,
    snippet: str,
    expected_rule: str,
) -> None:
    """Scanner flags static, aliased, dynamic-import, and non-False allow_pickle calls."""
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
        "import pickle as pk\npk.load(open('x', 'rb'))\n",
        encoding="utf-8",
    )

    violations = scan_directory_for_unsafe_deserialization(tmp_path / "kadi")
    assert len(violations) >= 2
    assert any("future_subpkg/nested.py" in v.path for v in violations)


# ---------------------------------------------------------------------------
# Scanner negative tests (must NOT flag safe patterns or documentation)
# ---------------------------------------------------------------------------


@pytest.mark.security
def test_scanner_allows_docstrings_comments_json_arrow_safe_numpy_and_safe_importlib() -> (
    None
):
    """Comments, docstrings, JSON, Arrow IPC, numpy allow_pickle=False, and safe importlib pass."""
    safe_source = '''"""Module using JSON and Arrow IPC without pickle or shelve."""

import importlib
import json
import numpy as np
import pandas as pd


def load_safe(path: str) -> object:
    # Never use pickle.loads or pandas.read_pickle here.
    _ = importlib.import_module("openpyxl")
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
