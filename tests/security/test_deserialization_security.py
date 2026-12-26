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
    }
)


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
) -> bool:
    """Track constants, dynamic-import callables, module aliases, and watched attribute aliases.

    Returns ``True`` when a new or updated binding is recorded.
    """
    val_str = _resolve_static_string(value, bindings.string_constants)
    if val_str is not None:
        if bindings.string_constants.get(target_name) != val_str:
            bindings.string_constants[target_name] = val_str
            return True
        return False

    parts = _resolve_dotted_name(value)
    if parts is not None:
        if _is_builtin_dunder_import(parts, bindings):
            new_origin = ("builtins", "__import__")
            if bindings.symbol_aliases.get(target_name) != new_origin:
                bindings.symbol_aliases[target_name] = new_origin
                return True
            return False
        if _is_importlib_import_module(parts, bindings):
            new_origin = ("importlib", "import_module")
            if bindings.symbol_aliases.get(target_name) != new_origin:
                bindings.symbol_aliases[target_name] = new_origin
                return True
            return False
        if len(parts) == 1:
            source_name = parts[0]
            if source_name in bindings.symbol_aliases:
                propagated_sym = bindings.symbol_aliases[source_name]
                if bindings.symbol_aliases.get(target_name) != propagated_sym:
                    bindings.symbol_aliases[target_name] = propagated_sym
                    return True
            if source_name in bindings.module_aliases:
                propagated_mod = bindings.module_aliases[source_name]
                if bindings.module_aliases.get(target_name) != propagated_mod:
                    bindings.module_aliases[target_name] = propagated_mod
                    return True
            return False
        head, attr = parts[0], parts[-1]
        resolved_mod = bindings.module_aliases.get(head, head)
        is_watched_attr = (
            (resolved_mod == "numpy" and attr == "load")
            or (
                resolved_mod in _FORBIDDEN_ATTR_CALLS
                and attr in _FORBIDDEN_ATTR_CALLS[resolved_mod]
            )
            or attr in _FORBIDDEN_METHOD_NAMES
        )
        if is_watched_attr:
            watched_origin = (resolved_mod, attr)
            if bindings.symbol_aliases.get(target_name) != watched_origin:
                bindings.symbol_aliases[target_name] = watched_origin
                return True
        return False

    if isinstance(value, ast.Attribute) and isinstance(value.value, ast.Call):
        inner_parts = _resolve_dotted_name(value.value.func)
        if inner_parts is not None and (
            _is_builtin_dunder_import(inner_parts, bindings)
            or _is_importlib_import_module(inner_parts, bindings)
        ):
            mod_target = _extract_dynamic_import_target(value.value, bindings)
            if mod_target is not None and not mod_target.startswith("."):
                chained_origin = (mod_target.split(".")[0], value.attr)
                if bindings.symbol_aliases.get(target_name) != chained_origin:
                    bindings.symbol_aliases[target_name] = chained_origin
                    return True
        return False

    if isinstance(value, ast.Call):
        call_parts = _resolve_dotted_name(value.func)
        if call_parts is not None and (
            _is_builtin_dunder_import(call_parts, bindings)
            or _is_importlib_import_module(call_parts, bindings)
        ):
            mod_target = _extract_dynamic_import_target(value, bindings)
            if mod_target is not None and not mod_target.startswith("."):
                root_mod = mod_target.split(".")[0]
                if bindings.module_aliases.get(target_name) != root_mod:
                    bindings.module_aliases[target_name] = root_mod
                    return True
    return False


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

    # Second pass: resolve local string constants, module/function assignment aliases,
    # and chained dynamic-import bindings to a fixed point.
    assignments: list[tuple[str, ast.expr]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            target = node.targets[0]
            if isinstance(target, ast.Name):
                assignments.append((target.id, node.value))
        elif (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.value is not None
        ):
            assignments.append((node.target.id, node.value))

    for _ in range(8):
        changed = False
        for target_name, expr in assignments:
            if _record_assignment_binding(target_name, expr, bindings):
                changed = True
        if not changed:
            break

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
            elif orig_attr in _FORBIDDEN_METHOD_NAMES:
                found.append(
                    DeserializationViolation(
                        path=path_label,
                        lineno=node.lineno,
                        symbol=f"{bound_name} (-> {mod_root}.{orig_attr})",
                        rule="forbidden-pandas-pickle-method",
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


def _verify_lazy_exports_getattr_provenance(
    source: str,
    *,
    filename: str = "kadi/__init__.py",
) -> None:
    """Prove via AST that ``__getattr__`` only passes static ``_LAZY_EXPORTS`` targets to ``import_module``."""
    tree = ast.parse(source, filename=filename)

    # 1. Locate single module-level _LAZY_EXPORTS static dict definition.
    lazy_exports_defs: list[ast.Dict] = []
    for node in tree.body:
        if (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id == "_LAZY_EXPORTS"
        ):
            assert isinstance(node.value, ast.Dict), (
                "_LAZY_EXPORTS must be a dict literal"
            )
            lazy_exports_defs.append(node.value)
        elif (
            isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id == "_LAZY_EXPORTS"
        ):
            assert isinstance(node.value, ast.Dict), (
                "_LAZY_EXPORTS must be a dict literal"
            )
            lazy_exports_defs.append(node.value)
    assert len(lazy_exports_defs) == 1, "Expected exactly one _LAZY_EXPORTS definition"
    lazy_exports_node = lazy_exports_defs[0]
    assert len(lazy_exports_node.values) > 0
    for val in lazy_exports_node.values:
        assert isinstance(val, ast.Tuple) and len(val.elts) == 2
        mod_elt, attr_elt = val.elts
        assert isinstance(mod_elt, ast.Constant) and isinstance(mod_elt.value, str)
        assert isinstance(attr_elt, ast.Constant) and isinstance(attr_elt.value, str)
        assert mod_elt.value.startswith("kadi.")
        assert mod_elt.value.split(".")[0] not in _FORBIDDEN_DYNAMIC_MODULES

    # 2. Prove _LAZY_EXPORTS is never reassigned or mutated anywhere in the module.
    store_count = 0
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id == "_LAZY_EXPORTS":
            if isinstance(node.ctx, (ast.Store, ast.Del)):
                store_count += 1
        elif (
            isinstance(node, ast.Subscript)
            and isinstance(node.value, ast.Name)
            and node.value.id == "_LAZY_EXPORTS"
            and isinstance(node.ctx, (ast.Store, ast.Del))
        ):
            raise AssertionError("_LAZY_EXPORTS must not be mutated via subscript")
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "_LAZY_EXPORTS"
            and node.func.attr
            in {"update", "setdefault", "pop", "popitem", "clear", "__setitem__"}
        ):
            raise AssertionError(
                f"_LAZY_EXPORTS must not be mutated via .{node.func.attr}()"
            )
    assert store_count == 1, "_LAZY_EXPORTS must not be reassigned"

    # 3. Locate __getattr__(name) and its single importlib.import_module(var) call.
    getattr_fn = next(
        (
            n
            for n in tree.body
            if isinstance(n, ast.FunctionDef) and n.name == "__getattr__"
        ),
        None,
    )
    assert getattr_fn is not None, "__getattr__ not found"
    assert len(getattr_fn.args.args) == 1
    param_name = getattr_fn.args.args[0].arg

    import_calls = [
        n
        for n in ast.walk(getattr_fn)
        if isinstance(n, ast.Call)
        and _resolve_dotted_name(n.func) == ("importlib", "import_module")
    ]
    assert len(import_calls) == 1, "Expected exactly one importlib.import_module call"
    import_call = import_calls[0]
    assert len(import_call.args) == 1 and not import_call.keywords
    assert isinstance(import_call.args[0], ast.Name)
    target_var = import_call.args[0].id
    assert target_var != param_name, "import_module target must not be raw parameter"

    # 4. Prove target_var has exactly ONE binding in all of __getattr__.
    target_stores = [
        n
        for n in ast.walk(getattr_fn)
        if isinstance(n, ast.Name)
        and n.id == target_var
        and isinstance(n.ctx, ast.Store)
    ]
    assert len(target_stores) == 1, (
        f"{target_var!r} must be bound exactly once in __getattr__"
    )

    # 5. Prove that single binding unpacks _LAZY_EXPORTS[param_name] inside
    #    ``if <param_name> in _LAZY_EXPORTS:`` immediately before import_module(target_var).
    verified_guard = False
    for stmt in getattr_fn.body:
        if not isinstance(stmt, ast.If):
            continue
        test = stmt.test
        is_lazy_guard = (
            isinstance(test, ast.Compare)
            and isinstance(test.left, ast.Name)
            and test.left.id == param_name
            and len(test.ops) == 1
            and isinstance(test.ops[0], ast.In)
            and len(test.comparators) == 1
            and isinstance(test.comparators[0], ast.Name)
            and test.comparators[0].id == "_LAZY_EXPORTS"
        )
        if not is_lazy_guard:
            continue

        bind_idx: int | None = None
        import_idx: int | None = None
        for idx, sub_stmt in enumerate(stmt.body):
            if (
                isinstance(sub_stmt, ast.Assign)
                and len(sub_stmt.targets) == 1
                and isinstance(sub_stmt.targets[0], ast.Tuple)
                and len(sub_stmt.targets[0].elts) == 2
                and isinstance(sub_stmt.targets[0].elts[0], ast.Name)
                and sub_stmt.targets[0].elts[0].id == target_var
                and isinstance(sub_stmt.value, ast.Subscript)
                and isinstance(sub_stmt.value.value, ast.Name)
                and sub_stmt.value.value.id == "_LAZY_EXPORTS"
                and isinstance(sub_stmt.value.slice, ast.Name)
                and sub_stmt.value.slice.id == param_name
            ):
                bind_idx = idx
            if any(node is import_call for node in ast.walk(sub_stmt)):
                import_idx = idx
        if bind_idx is not None and import_idx is not None and bind_idx < import_idx:
            verified_guard = True
            break

    assert verified_guard, (
        f"importlib.import_module({target_var}) must directly use "
        f"'{target_var}, _ = _LAZY_EXPORTS[{param_name}]' under 'if {param_name} in _LAZY_EXPORTS:'"
    )


@pytest.mark.security
@pytest.mark.requirement("CC-05")
def test_allowed_dynamic_import_callsites_have_strictly_static_safe_targets() -> None:
    """Every allowlisted dynamic import site is proven via AST to load only static safe modules."""
    assert _ALLOWED_DYNAMIC_IMPORT_CALLSITES == frozenset(
        {("kadi/__init__.py", "__getattr__")}
    )
    for rel_path, _ in _ALLOWED_DYNAMIC_IMPORT_CALLSITES:
        assert (_REPO_ROOT / rel_path).is_file(), (
            f"Missing allowlisted file: {rel_path}"
        )

    init_path = _KADI_ROOT / "__init__.py"
    _verify_lazy_exports_getattr_provenance(
        init_path.read_text(encoding="utf-8"),
        filename=str(init_path),
    )


@pytest.mark.security
@pytest.mark.parametrize(
    ("label", "bad_init_source"),
    [
        (
            "external_provenance",
            """
import importlib
_LAZY_EXPORTS = {"read_csv": ("kadi.io", "read_csv")}
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path = name
        return importlib.import_module(module_path)
""",
        ),
        (
            "wrong_mapping_source",
            """
import importlib
_LAZY_EXPORTS = {"read_csv": ("kadi.io", "read_csv")}
_EXTERNAL = {"evil": ("pickle", "loads")}
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, _ = _EXTERNAL[name]
        return importlib.import_module(module_path)
""",
        ),
        (
            "reassigned_module_path",
            """
import importlib
_LAZY_EXPORTS = {"read_csv": ("kadi.io", "read_csv")}
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, _ = _LAZY_EXPORTS[name]
        module_path = name
        return importlib.import_module(module_path)
""",
        ),
        (
            "mutated_lazy_exports",
            """
import importlib
_LAZY_EXPORTS = {"read_csv": ("kadi.io", "read_csv")}
_LAZY_EXPORTS["evil"] = ("pickle", "loads")
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, _ = _LAZY_EXPORTS[name]
        return importlib.import_module(module_path)
""",
        ),
    ],
)
def test_lazy_exports_provenance_proof_rejects_tampered_getattr(
    label: str,
    bad_init_source: str,
) -> None:
    """AST provenance proof fails if __getattr__ breaks the _LAZY_EXPORTS link."""
    with pytest.raises(AssertionError):
        _verify_lazy_exports_getattr_provenance(
            bad_init_source,
            filename=f"virtual/{label}.py",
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
            "numpy_load_assignment_alias_positional_true",
            "import numpy as np\ndef load_data(path):\n    load_npy = np.load\n    return load_npy(path, None, True)\n",
            "forbidden-numpy-allow-pickle",
        ),
        (
            "numpy_load_chained_assignment_alias",
            "import numpy as np\ndef load_data(path):\n    load_npy = np.load\n    runner = load_npy\n    return runner(path, allow_pickle=True)\n",
            "forbidden-numpy-allow-pickle",
        ),
        (
            "numpy_module_assignment_alias",
            "import numpy as np\ndef load_data(path):\n    np2 = np\n    return np2.load(path, None, True)\n",
            "forbidden-numpy-allow-pickle",
        ),
        (
            "numpy_dynamic_chained_attr_assignment_alias",
            "import importlib\nload_npy = importlib.import_module('numpy').load\nload_npy('a.npy', None, True)\n",
            "forbidden-numpy-allow-pickle",
        ),
        (
            "pandas_read_pickle_assignment_alias",
            "import pandas as pd\ndef f(path):\n    reader = pd.read_pickle\n    return reader(path)\n",
            "forbidden-deserialization-call",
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
@pytest.mark.parametrize(
    ("path_label", "source"),
    [
        (
            "kadi/__init__.py",
            "import importlib\ndef rogue_loader(module_name: str):\n    return importlib.import_module(module_name)\n",
        ),
        (
            "kadi/io/netcdf.py",
            "import importlib\ndef _import_optional_module(module_name: str):\n    return importlib.import_module(module_name)\n",
        ),
    ],
)
def test_scanner_rejects_unconstrained_importlib_outside_allowlisted_function(
    path_label: str,
    source: str,
) -> None:
    """Allowlist is scoped solely to (kadi/__init__.py, __getattr__)."""
    violations = scan_source_for_unsafe_deserialization(
        source,
        path_label=path_label,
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
