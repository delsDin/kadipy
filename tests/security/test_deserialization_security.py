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
_ALLOWED_DYNAMIC_IMPORT_CALLSITES: frozenset[tuple[str, str]] = frozenset(
    {
        ("kadi/__init__.py", "__getattr__"),
        ("kadi/io/netcdf.py", "_import_optional_module"),
    }
)
_ALLOWED_NETCDF_OPTIONAL_MODULES: frozenset[str] = frozenset({"xarray", "netCDF4"})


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
    """Return ``True`` if ``numpy.load`` allows pickle via positional/keyword args or unpacking."""
    for arg in call.args[:3]:
        if isinstance(arg, ast.Starred):
            return True
    if len(call.args) >= 3:
        pos_allow_pickle = call.args[2]
        is_explicit_false = (
            isinstance(pos_allow_pickle, ast.Constant)
            and pos_allow_pickle.value is False
        )
        if not is_explicit_false:
            return True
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
        if isinstance(call.args[0], ast.Starred):
            return None
        return _resolve_static_string(call.args[0], bindings.string_constants)
    for kw in call.keywords:
        if kw.arg is None:
            return None
        if kw.arg == "name":
            return _resolve_static_string(kw.value, bindings.string_constants)
    return None


def _record_assignment_binding(
    target_name: str,
    value: ast.expr,
    bindings: _ScanBindings,
) -> None:
    """Track simple constant strings, dynamic-import callables, and module aliases."""
    val_str = _resolve_static_string(value, bindings.string_constants)
    if val_str is not None:
        bindings.string_constants[target_name] = val_str
        return
    parts = _resolve_dotted_name(value)
    if parts is not None:
        if _is_builtin_dunder_import(parts, bindings):
            bindings.symbol_aliases[target_name] = ("builtins", "__import__")
        elif _is_importlib_import_module(parts, bindings):
            bindings.symbol_aliases[target_name] = ("importlib", "import_module")
        return
    if isinstance(value, ast.Call):
        call_parts = _resolve_dotted_name(value.func)
        if call_parts is not None and (
            _is_builtin_dunder_import(call_parts, bindings)
            or _is_importlib_import_module(call_parts, bindings)
        ):
            mod_target = _extract_dynamic_import_target(value, bindings)
            if mod_target is not None and not mod_target.startswith("."):
                bindings.module_aliases[target_name] = mod_target.split(".")[0]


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
            if isinstance(target, ast.Name):
                _record_assignment_binding(target.id, node.value, bindings)
        elif (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.value is not None
        ):
            _record_assignment_binding(node.target.id, node.value, bindings)

    return (bindings, violations)


def _check_resolved_module_attr_call(
    node: ast.Call,
    *,
    resolved_mod: str,
    attr: str,
    display_symbol: str,
    path_label: str,
) -> list[DeserializationViolation]:
    """Check an attribute call once its target module root and attribute name are known."""
    found: list[DeserializationViolation] = []
    if (
        resolved_mod in _FORBIDDEN_ATTR_CALLS
        and attr in _FORBIDDEN_ATTR_CALLS[resolved_mod]
    ):
        found.append(
            DeserializationViolation(
                path=path_label,
                lineno=node.lineno,
                symbol=display_symbol,
                rule="forbidden-deserialization-call",
            )
        )
    elif resolved_mod == "numpy" and attr == "load" and _has_unsafe_allow_pickle(node):
        found.append(
            DeserializationViolation(
                path=path_label,
                lineno=node.lineno,
                symbol=f"{display_symbol}(allow_pickle=...)",
                rule="forbidden-numpy-allow-pickle",
            )
        )
    elif attr in _FORBIDDEN_METHOD_NAMES:
        found.append(
            DeserializationViolation(
                path=path_label,
                lineno=node.lineno,
                symbol=display_symbol,
                rule="forbidden-pandas-pickle-method",
            )
        )
    return found


def _check_call_node(
    node: ast.Call,
    *,
    path_label: str,
    bindings: _ScanBindings,
    enclosing_function: str | None = None,
) -> list[DeserializationViolation]:
    """Inspect one ``ast.Call`` node for forbidden deserialization or dynamic imports."""
    found: list[DeserializationViolation] = []
    parts = _resolve_dotted_name(node.func)
    if parts is None:
        if isinstance(node.func, ast.Attribute):
            attr = node.func.attr
            if isinstance(node.func.value, ast.Call):
                inner_parts = _resolve_dotted_name(node.func.value.func)
                if inner_parts is not None and (
                    _is_builtin_dunder_import(inner_parts, bindings)
                    or _is_importlib_import_module(inner_parts, bindings)
                ):
                    mod_target = _extract_dynamic_import_target(
                        node.func.value,
                        bindings,
                    )
                    if mod_target is not None and not mod_target.startswith("."):
                        return _check_resolved_module_attr_call(
                            node,
                            resolved_mod=mod_target.split(".")[0],
                            attr=attr,
                            display_symbol=f"{mod_target}.{attr}",
                            path_label=path_label,
                        )
            if attr in _FORBIDDEN_METHOD_NAMES:
                found.append(
                    DeserializationViolation(
                        path=path_label,
                        lineno=node.lineno,
                        symbol=f"<expr>.{attr}",
                        rule="forbidden-pandas-pickle-method",
                    )
                )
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
        if target_mod is not None and not target_mod.startswith("."):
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

        is_allowed_site = (
            enclosing_function is not None
            and (path_label, enclosing_function) in _ALLOWED_DYNAMIC_IMPORT_CALLSITES
        )
        if not is_allowed_site:
            found.append(
                DeserializationViolation(
                    path=path_label,
                    lineno=node.lineno,
                    symbol=f"{'.'.join(parts)}({target_mod or '<dynamic>'!r})",
                    rule="forbidden-unconstrained-dynamic-import",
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
    return _check_resolved_module_attr_call(
        node,
        resolved_mod=resolved_mod,
        attr=attr,
        display_symbol=".".join(parts),
        path_label=path_label,
    )


class _CallScanner(ast.NodeVisitor):
    """AST visitor tracking enclosing function scope for call inspection."""

    def __init__(self, *, path_label: str, bindings: _ScanBindings) -> None:
        self._path_label = path_label
        self._bindings = bindings
        self._func_stack: list[str] = []
        self.violations: list[DeserializationViolation] = []

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._func_stack.append(node.name)
        self.generic_visit(node)
        self._func_stack.pop()

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._func_stack.append(node.name)
        self.generic_visit(node)
        self._func_stack.pop()

    def visit_Call(self, node: ast.Call) -> None:
        enclosing = ".".join(self._func_stack) if self._func_stack else None
        self.violations.extend(
            _check_call_node(
                node,
                path_label=self._path_label,
                bindings=self._bindings,
                enclosing_function=enclosing,
            )
        )
        self.generic_visit(node)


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
    scanner = _CallScanner(path_label=path_label, bindings=bindings)
    scanner.visit(tree)
    violations.extend(scanner.violations)
    return violations


def scan_directory_for_unsafe_deserialization(
    root: Path,
) -> list[DeserializationViolation]:
    """Scan every ``*.py`` file recursively under ``root`` without importing them."""
    all_violations: list[DeserializationViolation] = []
    for py_file in sorted(root.rglob("*.py")):
        rel = (
            py_file.relative_to(root.parent).as_posix()
            if root.parent in py_file.parents
            else py_file.as_posix()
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
def test_allowed_dynamic_import_callsites_have_strictly_static_safe_targets() -> None:
    """Every allowlisted dynamic import site is proven via AST to load only static safe modules."""
    for rel_path, _ in _ALLOWED_DYNAMIC_IMPORT_CALLSITES:
        assert (_REPO_ROOT / rel_path).is_file(), (
            f"Missing allowlisted file: {rel_path}"
        )

    # 1. Verify kadi/__init__.py::_LAZY_EXPORTS maps strictly to static kadi.* strings
    init_path = _KADI_ROOT / "__init__.py"
    init_tree = ast.parse(
        init_path.read_text(encoding="utf-8"), filename=str(init_path)
    )
    lazy_exports_node: ast.Dict | None = None
    for node in init_tree.body:
        if (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id == "_LAZY_EXPORTS"
            and isinstance(node.value, ast.Dict)
        ):
            lazy_exports_node = node.value
            break
        if (
            isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id == "_LAZY_EXPORTS"
            and isinstance(node.value, ast.Dict)
        ):
            lazy_exports_node = node.value
            break
    assert lazy_exports_node is not None
    assert len(lazy_exports_node.values) > 0
    for val in lazy_exports_node.values:
        assert isinstance(val, ast.Tuple) and len(val.elts) == 2
        mod_elt, attr_elt = val.elts
        assert isinstance(mod_elt, ast.Constant) and isinstance(mod_elt.value, str)
        assert isinstance(attr_elt, ast.Constant) and isinstance(attr_elt.value, str)
        assert mod_elt.value.startswith("kadi.")
        assert mod_elt.value.split(".")[0] not in _FORBIDDEN_DYNAMIC_MODULES

    # Verify __getattr__ contains a single importlib.import_module(module_path) call
    # sourced from _LAZY_EXPORTS[...]
    getattr_fn = next(
        (
            n
            for n in init_tree.body
            if isinstance(n, ast.FunctionDef) and n.name == "__getattr__"
        ),
        None,
    )
    assert getattr_fn is not None
    getattr_import_calls = [
        n
        for n in ast.walk(getattr_fn)
        if isinstance(n, ast.Call)
        and _resolve_dotted_name(n.func) == ("importlib", "import_module")
    ]
    assert len(getattr_import_calls) == 1
    assert len(getattr_import_calls[0].args) == 1
    assert isinstance(getattr_import_calls[0].args[0], ast.Name)
    assert getattr_import_calls[0].args[0].id == "module_path"

    # 2. Verify kadi/io/netcdf.py::_import_optional_module is called solely with static
    #    literals in {"xarray", "netCDF4"} and never imported/called from other files.
    netcdf_path = _KADI_ROOT / "io" / "netcdf.py"
    netcdf_tree = ast.parse(
        netcdf_path.read_text(encoding="utf-8"),
        filename=str(netcdf_path),
    )
    opt_fn = next(
        (
            n
            for n in netcdf_tree.body
            if isinstance(n, ast.FunctionDef) and n.name == "_import_optional_module"
        ),
        None,
    )
    assert opt_fn is not None
    opt_import_calls = [
        n
        for n in ast.walk(opt_fn)
        if isinstance(n, ast.Call)
        and _resolve_dotted_name(n.func) == ("importlib", "import_module")
    ]
    assert len(opt_import_calls) == 1
    assert len(opt_import_calls[0].args) == 1
    assert isinstance(opt_import_calls[0].args[0], ast.Name)
    assert opt_import_calls[0].args[0].id == "module_name"
    optional_calls: list[str] = []
    for node in ast.walk(netcdf_tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "_import_optional_module"
        ):
            assert len(node.args) == 1 and not node.keywords
            arg = node.args[0]
            assert isinstance(arg, ast.Constant) and isinstance(arg.value, str)
            assert arg.value in _ALLOWED_NETCDF_OPTIONAL_MODULES
            optional_calls.append(arg.value)
    assert set(optional_calls) == _ALLOWED_NETCDF_OPTIONAL_MODULES

    for py_file in sorted(_KADI_ROOT.rglob("*.py")):
        if py_file == netcdf_path:
            continue
        other_tree = ast.parse(
            py_file.read_text(encoding="utf-8"),
            filename=str(py_file),
        )
        for node in ast.walk(other_tree):
            if isinstance(node, ast.ImportFrom):
                assert all(
                    alias.name != "_import_optional_module" for alias in node.names
                ), f"{py_file} must not import _import_optional_module"
            elif isinstance(node, ast.Name):
                assert node.id != "_import_optional_module", (
                    f"{py_file} must not reference _import_optional_module"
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
            "numpy_allow_pickle_positional_true",
            "import numpy as np\ndef f(p):\n    return np.load(p, None, True)\n",
            "forbidden-numpy-allow-pickle",
        ),
        (
            "numpy_allow_pickle_positional_variable",
            "import numpy as np\ndef f(p, flag):\n    return np.load(p, None, flag)\n",
            "forbidden-numpy-allow-pickle",
        ),
        (
            "numpy_allow_pickle_positional_starargs",
            "import numpy as np\ndef f(args):\n    return np.load(*args)\n",
            "forbidden-numpy-allow-pickle",
        ),
        (
            "numpy_allow_pickle_positional_partial_starargs",
            "import numpy as np\ndef f(p, rest):\n    return np.load(p, *rest)\n",
            "forbidden-numpy-allow-pickle",
        ),
        (
            "numpy_dynamic_alias_positional_true",
            "import importlib\nnp_mod = importlib.import_module('numpy')\nnp_mod.load('a.npy', None, True)\n",
            "forbidden-numpy-allow-pickle",
        ),
        (
            "numpy_chained_dynamic_import_allow_pickle_true",
            "import importlib\nimportlib.import_module('numpy').load('a.npy', allow_pickle=True)\n",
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
            "importlib_import_module_unknown_variable",
            "import importlib\ndef decode(blob, module_name):\n    loader = importlib.import_module(module_name)\n    return loader.loads(blob)\n",
            "forbidden-unconstrained-dynamic-import",
        ),
        (
            "importlib_import_module_aliased_dynamic_call",
            "from importlib import import_module as im\ndef f(get_name):\n    return im(get_name())\n",
            "forbidden-unconstrained-dynamic-import",
        ),
        (
            "importlib_import_module_starargs",
            "import importlib\ndef f(args):\n    return importlib.import_module(*args)\n",
            "forbidden-unconstrained-dynamic-import",
        ),
        (
            "importlib_import_module_relative_target",
            "import importlib\ndef f(pkg):\n    return importlib.import_module('.pickle', package=pkg)\n",
            "forbidden-unconstrained-dynamic-import",
        ),
        (
            "importlib_dynamic_pandas_read_pickle",
            "import importlib\npd_mod = importlib.import_module('pandas')\npd_mod.read_pickle('f.pkl')\n",
            "forbidden-deserialization-call",
        ),
        (
            "importlib_chained_pandas_read_pickle",
            "import importlib\nimportlib.import_module('pandas').read_pickle('f.pkl')\n",
            "forbidden-deserialization-call",
        ),
        (
            "chained_expression_to_pickle",
            "def f(get_df):\n    get_df().to_pickle('f.pkl')\n",
            "forbidden-pandas-pickle-method",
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
def test_scanner_rejects_unconstrained_importlib_outside_allowlisted_function() -> None:
    """Allowlist is scoped to exact (file, function), not the whole file."""
    source = (
        "import importlib\n"
        "def rogue_loader(module_name: str):\n"
        "    return importlib.import_module(module_name)\n"
    )
    violations = scan_source_for_unsafe_deserialization(
        source,
        path_label="kadi/io/netcdf.py",
    )
    assert len(violations) == 1
    assert violations[0].rule == "forbidden-unconstrained-dynamic-import"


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
    arr_kw = np.load(path, allow_pickle=False)
    arr_pos = np.load(path, None, False)
    df = pd.DataFrame({"a": [1, 2]})
    _ = df.to_json(orient="table")
    return (data, arr_kw, arr_pos)
'''
    violations = scan_source_for_unsafe_deserialization(
        safe_source,
        path_label="virtual/safe.py",
    )
    assert violations == []
