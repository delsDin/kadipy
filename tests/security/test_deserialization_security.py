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
from types import MappingProxyType
from typing import Any, cast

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
    """Monotone static alias sets collected from a single module AST.

    Every set only grows across fixed-point iterations over the finite universe
    of identifiers and bounded literal combinations present in the module AST,
    guaranteeing termination without arbitrary iteration caps.
    """

    module_aliases: dict[str, set[str]]
    symbol_aliases: dict[str, set[tuple[str, str]]]
    string_constants: dict[str, set[str]]
    dynamic_string_vars: set[str]
    max_string_length: int


def _unwrap_named_expr(expr: ast.expr) -> ast.expr:
    """Unwrap walrus expressions so callers inspect the underlying expression."""
    while isinstance(expr, ast.NamedExpr):
        expr = expr.value
    return expr


def _resolve_dotted_name(node: ast.expr) -> tuple[str, ...] | None:
    """Resolve nested ``ast.Attribute`` / ``ast.Name`` (and walrus) into path segments."""
    node = _unwrap_named_expr(node)
    if isinstance(node, ast.Name):
        return (node.id,)
    if isinstance(node, ast.Attribute):
        parent = _resolve_dotted_name(node.value)
        if parent is not None:
            return (*parent, node.attr)
    return None


def _resolve_static_strings(
    node: ast.expr,
    bindings: _ScanBindings,
) -> set[str] | None:
    """Resolve all statically known string values for ``node``, or ``None`` if dynamic."""
    node = _unwrap_named_expr(node)
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return {node.value}
    if isinstance(node, ast.Name):
        if node.id in bindings.dynamic_string_vars:
            return None
        vals = bindings.string_constants.get(node.id)
        return set(vals) if vals else None
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left = _resolve_static_strings(node.left, bindings)
        right = _resolve_static_strings(node.right, bindings)
        if left is not None and right is not None:
            combined: set[str] = set()
            for lhs in left:
                for rhs in right:
                    joined = lhs + rhs
                    if len(joined) <= bindings.max_string_length:
                        combined.add(joined)
                    else:
                        return None
            return combined or None
    return None


def _has_unsafe_allow_pickle(call: ast.Call) -> bool:
    """Return ``True`` if ``numpy.load`` allows pickle via positional/keyword args or unpacking."""
    for arg in call.args[:3]:
        if isinstance(arg, ast.Starred):
            return True
    if len(call.args) >= 3:
        pos_allow_pickle = _unwrap_named_expr(call.args[2])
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
            kw_value = _unwrap_named_expr(kw.value)
            is_explicit_false = (
                isinstance(kw_value, ast.Constant) and kw_value.value is False
            )
            if not is_explicit_false:
                return True
    return False


def _is_builtin_dunder_import(
    parts: tuple[str, ...],
    bindings: _ScanBindings,
) -> bool:
    """Return ``True`` if ``parts`` can refer to ``__import__`` (direct or aliased)."""
    if parts == ("__import__",):
        return True
    if len(parts) == 1:
        return ("builtins", "__import__") in bindings.symbol_aliases.get(
            parts[0], set()
        )
    head, attr = parts[0], parts[-1]
    resolved_mods = bindings.module_aliases.get(head) or {head}
    return "builtins" in resolved_mods and attr == "__import__"


def _is_importlib_import_module(
    parts: tuple[str, ...],
    bindings: _ScanBindings,
) -> bool:
    """Return ``True`` if ``parts`` can refer to ``importlib.import_module``."""
    if len(parts) == 1:
        return ("importlib", "import_module") in bindings.symbol_aliases.get(
            parts[0], set()
        )
    head, attr = parts[0], parts[-1]
    resolved_mods = bindings.module_aliases.get(head) or {head}
    return "importlib" in resolved_mods and attr == "import_module"


def _extract_dynamic_import_targets(
    call: ast.Call,
    bindings: _ScanBindings,
) -> set[str] | None:
    """Extract all statically resolvable module names from a dynamic import call."""
    if call.args:
        if isinstance(call.args[0], ast.Starred):
            return None
        return _resolve_static_strings(call.args[0], bindings)
    for kw in call.keywords:
        if kw.arg is None:
            return None
        if kw.arg == "name":
            return _resolve_static_strings(kw.value, bindings)
    return None


def _extract_assignment_pairs(
    target: ast.expr,
    value: ast.expr,
) -> list[tuple[str, ast.expr]]:
    """Pair assignment targets with corresponding value expressions recursively."""
    if isinstance(target, ast.Name):
        return [(target.id, value)]
    if (
        isinstance(target, (ast.Tuple, ast.List))
        and isinstance(value, (ast.Tuple, ast.List))
        and len(target.elts) == len(value.elts)
    ):
        pairs: list[tuple[str, ast.expr]] = []
        for t_elt, v_elt in zip(target.elts, value.elts, strict=True):
            pairs.extend(_extract_assignment_pairs(t_elt, v_elt))
        return pairs
    return []


def _add_to_set_map[K, V](mapping: dict[K, set[V]], key: K, values: set[V]) -> bool:
    """Insert ``values`` into ``mapping[key]`` monotonically; return ``True`` if it grew."""
    if not values:
        return False
    bucket = mapping.setdefault(key, set())
    before = len(bucket)
    bucket.update(values)
    return len(bucket) > before


def _is_dynamic_string_expr(
    node: ast.expr,
    bindings: _ScanBindings,
    assigned_names: frozenset[str],
) -> bool:
    """Return ``True`` if ``node`` cannot be guaranteed to evaluate to a static string.

    Unknown calls, method calls, conditional expressions, f-strings, subscript
    lookups, references to unassigned names (parameters, imports, globals), and
    concatenations involving any dynamic sub-expression are treated as dynamic.
    """
    node = _unwrap_named_expr(node)
    if isinstance(node, ast.Constant):
        return not isinstance(node.value, str)
    if isinstance(node, ast.Name):
        return node.id in bindings.dynamic_string_vars or node.id not in assigned_names
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _is_dynamic_string_expr(
            node.left,
            bindings,
            assigned_names,
        ) or _is_dynamic_string_expr(
            node.right,
            bindings,
            assigned_names,
        )
    return True


def _extract_target_names(target: ast.expr) -> set[str]:
    """Collect every variable name bound by a target expression (for/with/unpacking)."""
    if isinstance(target, ast.Name):
        return {target.id}
    if isinstance(target, (ast.Tuple, ast.List)):
        names: set[str] = set()
        for elt in target.elts:
            names.update(_extract_target_names(elt))
        return names
    if isinstance(target, ast.Starred):
        return _extract_target_names(target.value)
    return set()


def _record_assignment_binding(
    target_name: str,
    value: ast.expr,
    bindings: _ScanBindings,
    assigned_names: frozenset[str],
) -> bool:
    """Record monotone bindings for ``target_name = value``.

    Returns ``True`` when any binding set grows during this fixed-point step.
    """
    changed = False
    value = _unwrap_named_expr(value)

    if _is_dynamic_string_expr(value, bindings, assigned_names):
        if target_name not in bindings.dynamic_string_vars:
            bindings.dynamic_string_vars.add(target_name)
            changed = True
    else:
        resolved_strings = _resolve_static_strings(value, bindings)
        if resolved_strings is not None and _add_to_set_map(
            bindings.string_constants,
            target_name,
            resolved_strings,
        ):
            changed = True

    parts = _resolve_dotted_name(value)
    if parts is not None:
        if _is_builtin_dunder_import(parts, bindings):
            if _add_to_set_map(
                bindings.symbol_aliases,
                target_name,
                {("builtins", "__import__")},
            ):
                changed = True
        if _is_importlib_import_module(parts, bindings):
            if _add_to_set_map(
                bindings.symbol_aliases,
                target_name,
                {("importlib", "import_module")},
            ):
                changed = True
        if len(parts) == 1:
            source_name = parts[0]
            if _add_to_set_map(
                bindings.symbol_aliases,
                target_name,
                bindings.symbol_aliases.get(source_name, set()),
            ):
                changed = True
            if _add_to_set_map(
                bindings.module_aliases,
                target_name,
                bindings.module_aliases.get(source_name, set()),
            ):
                changed = True
            return changed

        head, attr = parts[0], parts[-1]
        resolved_mods = bindings.module_aliases.get(head) or {head}
        watched_origins: set[tuple[str, str]] = set()
        for resolved_mod in resolved_mods:
            is_watched = (
                (resolved_mod == "numpy" and attr == "load")
                or (
                    resolved_mod in _FORBIDDEN_ATTR_CALLS
                    and attr in _FORBIDDEN_ATTR_CALLS[resolved_mod]
                )
                or attr in _FORBIDDEN_METHOD_NAMES
            )
            if is_watched:
                watched_origins.add((resolved_mod, attr))
        if _add_to_set_map(bindings.symbol_aliases, target_name, watched_origins):
            changed = True
        return changed

    if isinstance(value, ast.Attribute):
        inner = _unwrap_named_expr(value.value)
        if isinstance(inner, ast.Call):
            inner_parts = _resolve_dotted_name(inner.func)
            if inner_parts is not None and (
                _is_builtin_dunder_import(inner_parts, bindings)
                or _is_importlib_import_module(inner_parts, bindings)
            ):
                mod_targets = _extract_dynamic_import_targets(inner, bindings)
                if mod_targets is not None:
                    origins = {
                        (mod_target.split(".")[0], value.attr)
                        for mod_target in mod_targets
                        if not mod_target.startswith(".")
                    }
                    if _add_to_set_map(bindings.symbol_aliases, target_name, origins):
                        changed = True
        return changed

    if isinstance(value, ast.Call):
        call_parts = _resolve_dotted_name(value.func)
        if call_parts is not None and (
            _is_builtin_dunder_import(call_parts, bindings)
            or _is_importlib_import_module(call_parts, bindings)
        ):
            mod_targets = _extract_dynamic_import_targets(value, bindings)
            if mod_targets is not None:
                roots = {
                    mod_target.split(".")[0]
                    for mod_target in mod_targets
                    if not mod_target.startswith(".")
                }
                if _add_to_set_map(bindings.module_aliases, target_name, roots):
                    changed = True
    return changed


def _record_augassign_binding(
    aug_idx: int,
    target_name: str,
    op: ast.operator,
    value: ast.expr,
    bindings: _ScanBindings,
    assigned_names: frozenset[str],
    aug_produced: list[set[str]],
) -> bool:
    """Record monotone bindings for augmented assignments (e.g. ``name += expr``)."""
    if (
        not isinstance(op, ast.Add)
        or target_name in bindings.dynamic_string_vars
        or _is_dynamic_string_expr(value, bindings, assigned_names)
    ):
        if target_name not in bindings.dynamic_string_vars:
            bindings.dynamic_string_vars.add(target_name)
            return True
        return False

    later_or_same_produced: set[str] = set()
    for j in range(aug_idx, len(aug_produced)):
        later_or_same_produced.update(aug_produced[j])
    lhs_strings = (
        bindings.string_constants.get(target_name, set()) - later_or_same_produced
    )
    rhs_strings = _resolve_static_strings(value, bindings)
    if lhs_strings and rhs_strings:
        combined: set[str] = set()
        for lhs in lhs_strings:
            for rhs in rhs_strings:
                joined = lhs + rhs
                if len(joined) <= bindings.max_string_length:
                    combined.add(joined)
                else:
                    if target_name not in bindings.dynamic_string_vars:
                        bindings.dynamic_string_vars.add(target_name)
                        return True
                    return False
        aug_produced[aug_idx].update(combined)
        return _add_to_set_map(bindings.string_constants, target_name, combined)
    return False


def _extract_arg_names(args: ast.arguments) -> set[str]:
    """Return every parameter name declared by a function or lambda signature."""
    all_args = [
        *args.posonlyargs,
        *args.args,
        *args.kwonlyargs,
    ]
    if args.vararg is not None:
        all_args.append(args.vararg)
    if args.kwarg is not None:
        all_args.append(args.kwarg)
    return {arg.arg for arg in all_args}


def _collect_bindings(
    tree: ast.AST,
    *,
    path_label: str,
) -> tuple[_ScanBindings, list[DeserializationViolation]]:
    """Collect module, symbol, and constant alias sets to a true fixed point."""
    total_literal_len = sum(
        len(n.value)
        for n in ast.walk(tree)
        if isinstance(n, ast.Constant) and isinstance(n.value, str)
    )
    bindings = _ScanBindings(
        module_aliases={},
        symbol_aliases={},
        string_constants={},
        dynamic_string_vars=set(),
        max_string_length=max(total_literal_len, 1),
    )
    violations: list[DeserializationViolation] = []

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]
                bound = alias.asname or root
                _add_to_set_map(bindings.module_aliases, bound, {root})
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
                _add_to_set_map(bindings.symbol_aliases, bound, {(root, alias.name)})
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
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            bindings.dynamic_string_vars.update(_extract_arg_names(node.args))
        elif isinstance(node, (ast.For, ast.AsyncFor)):
            bindings.dynamic_string_vars.update(_extract_target_names(node.target))
        elif isinstance(node, ast.comprehension):
            bindings.dynamic_string_vars.update(_extract_target_names(node.target))
        elif isinstance(node, (ast.With, ast.AsyncWith)):
            for item in node.items:
                if item.optional_vars is not None:
                    bindings.dynamic_string_vars.update(
                        _extract_target_names(item.optional_vars)
                    )
        elif isinstance(node, ast.ExceptHandler) and node.name is not None:
            bindings.dynamic_string_vars.add(node.name)
        elif isinstance(node, (ast.MatchAs, ast.MatchStar)) and node.name is not None:
            bindings.dynamic_string_vars.add(node.name)
        elif isinstance(node, ast.MatchMapping) and node.rest is not None:
            bindings.dynamic_string_vars.add(node.rest)

    assignments: list[tuple[str, ast.expr]] = []
    aug_assignments: list[tuple[str, ast.operator, ast.expr]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                pairs = _extract_assignment_pairs(target, node.value)
                if pairs:
                    assignments.extend(pairs)
                else:
                    bindings.dynamic_string_vars.update(_extract_target_names(target))
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            pairs = _extract_assignment_pairs(node.target, node.value)
            if pairs:
                assignments.extend(pairs)
            else:
                bindings.dynamic_string_vars.update(_extract_target_names(node.target))
        elif isinstance(node, ast.NamedExpr):
            assignments.append((node.target.id, node.value))
        elif isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name):
            aug_assignments.append((node.target.id, node.op, node.value))

    assigned_names = frozenset(target_name for target_name, _ in assignments)
    aug_produced: list[set[str]] = [set() for _ in aug_assignments]

    # True fixed point: monotone set growth over a finite lattice always converges.
    changed = True
    while changed:
        changed = False
        for target_name, expr in assignments:
            if _record_assignment_binding(target_name, expr, bindings, assigned_names):
                changed = True
        for aug_idx, (target_name, op, rhs) in enumerate(aug_assignments):
            if _record_augassign_binding(
                aug_idx,
                target_name,
                op,
                rhs,
                bindings,
                assigned_names,
                aug_produced,
            ):
                changed = True

    # Second monotone closure: any variable whose assignment still failed to
    # resolve to static strings (e.g. an uninitialized alias cycle) becomes
    # dynamic so a previous static literal cannot mask an unresolved assignment.
    changed = True
    while changed:
        changed = False
        for target_name, expr in assignments:
            if (
                target_name not in bindings.dynamic_string_vars
                and _resolve_static_strings(expr, bindings) is None
            ):
                bindings.dynamic_string_vars.add(target_name)
                changed = True
        for target_name, op, rhs in aug_assignments:
            if target_name not in bindings.dynamic_string_vars and (
                not isinstance(op, ast.Add)
                or _resolve_static_strings(rhs, bindings) is None
            ):
                bindings.dynamic_string_vars.add(target_name)
                changed = True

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
    func = _unwrap_named_expr(node.func)
    parts = _resolve_dotted_name(func)
    if parts is None:
        if isinstance(func, ast.Attribute):
            attr = func.attr
            base = _unwrap_named_expr(func.value)
            if isinstance(base, ast.Call):
                inner_parts = _resolve_dotted_name(base.func)
                if inner_parts is not None and (
                    _is_builtin_dunder_import(inner_parts, bindings)
                    or _is_importlib_import_module(inner_parts, bindings)
                ):
                    mod_targets = _extract_dynamic_import_targets(base, bindings)
                    if mod_targets is not None:
                        for mod_target in sorted(mod_targets):
                            if not mod_target.startswith("."):
                                found.extend(
                                    _check_resolved_module_attr_call(
                                        node,
                                        resolved_mod=mod_target.split(".")[0],
                                        attr=attr,
                                        display_symbol=f"{mod_target}.{attr}",
                                        path_label=path_label,
                                    )
                                )
                        if found:
                            return found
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
        targets = _extract_dynamic_import_targets(node, bindings)
        label = ",".join(sorted(targets)) if targets else "<dynamic>"
        found.append(
            DeserializationViolation(
                path=path_label,
                lineno=node.lineno,
                symbol=f"{'.'.join(parts)}({label!r})",
                rule="forbidden-builtin-dynamic-import",
            )
        )
        return found

    if _is_importlib_import_module(parts, bindings):
        targets = _extract_dynamic_import_targets(node, bindings)
        if targets is not None and all(not t.startswith(".") for t in targets):
            for target_mod in sorted(targets):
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
            label = ",".join(sorted(targets)) if targets else "<dynamic>"
            found.append(
                DeserializationViolation(
                    path=path_label,
                    lineno=node.lineno,
                    symbol=f"{'.'.join(parts)}({label!r})",
                    rule="forbidden-unconstrained-dynamic-import",
                )
            )
        return found

    if len(parts) == 1:
        bound_name = parts[0]
        origins = bindings.symbol_aliases.get(bound_name, set())
        for mod_root, orig_attr in sorted(origins):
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
    resolved_mods = bindings.module_aliases.get(head) or {head}
    for resolved_mod in sorted(resolved_mods):
        found.extend(
            _check_resolved_module_attr_call(
                node,
                resolved_mod=resolved_mod,
                attr=attr,
                display_symbol=".".join(parts),
                path_label=path_label,
            )
        )
    return found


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


_PROTECTED_NAMESPACE_NAMES: frozenset[str] = frozenset(
    {
        "_LAZY_EXPORTS",
        "__getattr__",
        "__setattr__",
        "__delattr__",
        "__getattribute__",
        "__dict__",
        "__globals__",
        "__builtins__",
        "__subclasses__",
        "__loader__",
        "__spec__",
        "__import__",
    }
)
_FORBIDDEN_GLOBAL_NAMES: frozenset[str] = frozenset(
    {
        "__builtins__",
        "__loader__",
        "__spec__",
        "__import__",
    }
)
_FORBIDDEN_NAMESPACE_ATTRS: frozenset[str] = frozenset(
    {
        "__dict__",
        "__setattr__",
        "__delattr__",
        "__getattribute__",
        "__globals__",
        "__builtins__",
        "__subclasses__",
        "__class__",
        "__base__",
        "__bases__",
        "__mro__",
    }
)
_FORBIDDEN_REFLECTIVE_BUILTINS: tuple[str, ...] = (
    "locals",
    "vars",
    "setattr",
    "delattr",
    "exec",
    "eval",
    "compile",
)
_FORBIDDEN_OPERATOR_CALLABLES: tuple[str, ...] = (
    "attrgetter",
    "methodcaller",
)
_ALLOWED_ROOT_INIT_DIRECT_IMPORTS: frozenset[str] = frozenset(
    {"importlib", "logging", "warnings"}
)
_ALLOWED_ROOT_INIT_FROM_IMPORTS: dict[str, frozenset[str]] = {
    "__future__": frozenset({"annotations"}),
    "collections.abc": frozenset({"Mapping"}),
    "types": frozenset({"MappingProxyType"}),
}
_ALLOWED_ROOT_INIT_TOP_VARS: frozenset[str] = frozenset(
    {"__version__", "_LAZY_EXPORTS", "__all__", "_DEPRECATED"}
)
_ALLOWED_ROOT_INIT_TOP_FUNCS: frozenset[str] = frozenset(
    {"set_verbosity", "__getattr__", "__dir__"}
)
_ALLOWED_ROOT_INIT_CALLS: frozenset[tuple[str, ...]] = frozenset(
    {
        ("isinstance",),
        ("ValueError",),
        ("AttributeError",),
        ("sorted",),
        ("set",),
        ("__getattr__",),
        ("logging", "getLogger"),
        ("warnings", "warn"),
    }
)
_DICT_MUTATOR_METHODS: frozenset[str] = frozenset(
    {"update", "setdefault", "pop", "popitem", "clear", "__setitem__", "__delitem__"}
)


def _is_call_to_builtin(
    node: ast.expr,
    builtin_name: str,
    callable_aliases: set[str],
    builtins_mod_aliases: set[str] | None = None,
) -> bool:
    """Return ``True`` if ``node`` is a call to ``builtin_name`` (direct or aliased)."""
    unwrapped = _unwrap_named_expr(node)
    if not isinstance(unwrapped, ast.Call):
        return False
    parts = _resolve_dotted_name(unwrapped.func)
    if parts is None:
        return False
    if len(parts) == 1:
        return parts[0] == builtin_name or parts[0] in callable_aliases
    mod_aliases = builtins_mod_aliases or {"builtins"}
    return len(parts) == 2 and parts[0] in mod_aliases and parts[1] == builtin_name


def _verify_lazy_exports_getattr_provenance(
    source: str,
    *,
    filename: str = "kadi/__init__.py",
) -> None:
    """Prove via AST that ``_LAZY_EXPORTS`` is frozen, non-escaping, and sole source for unique ``__getattr__``."""
    tree = ast.parse(source, filename=filename)
    bindings, _ = _collect_bindings(tree, path_label=filename)

    # 1. Verify MappingProxyType is imported from types (directly or via types module).
    proxy_aliases: set[str] = set()
    types_aliases: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module == "types":
            for alias in node.names:
                if alias.name == "MappingProxyType":
                    proxy_aliases.add(alias.asname or "MappingProxyType")
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "types":
                    types_aliases.add(alias.asname or "types")

    # 2. Locate single module-level _LAZY_EXPORTS wrapped in MappingProxyType({...}).
    lazy_exports_defs: list[tuple[ast.Name, ast.Call, ast.Dict]] = []
    for node in tree.body:
        target_name_node: ast.Name | None = None
        rhs_expr: ast.expr | None = None
        if (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.target.id == "_LAZY_EXPORTS"
        ):
            target_name_node = node.target
            rhs_expr = node.value
        elif (
            isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id == "_LAZY_EXPORTS"
        ):
            target_name_node = node.targets[0]
            rhs_expr = node.value

        if target_name_node is None:
            continue

        assert isinstance(rhs_expr, ast.Call), (
            "_LAZY_EXPORTS must be wrapped in MappingProxyType({...})"
        )
        call_parts = _resolve_dotted_name(rhs_expr.func)
        is_mapping_proxy = call_parts is not None and (
            (len(call_parts) == 1 and call_parts[0] in proxy_aliases)
            or (
                len(call_parts) == 2
                and call_parts[0] in types_aliases
                and call_parts[1] == "MappingProxyType"
            )
        )
        assert is_mapping_proxy, (
            "_LAZY_EXPORTS must be constructed via types.MappingProxyType({...})"
        )
        assert (
            len(rhs_expr.args) == 1
            and not rhs_expr.keywords
            and isinstance(rhs_expr.args[0], ast.Dict)
        ), "MappingProxyType(...) must wrap a static dict literal"
        lazy_exports_defs.append((target_name_node, rhs_expr, rhs_expr.args[0]))

    assert len(lazy_exports_defs) == 1, "Expected exactly one _LAZY_EXPORTS definition"
    def_name_node, lazy_proxy_call_node, lazy_exports_dict = lazy_exports_defs[0]
    assert isinstance(def_name_node.ctx, ast.Store)
    assert len(lazy_exports_dict.values) > 0
    for key_node, val in zip(
        lazy_exports_dict.keys,
        lazy_exports_dict.values,
        strict=True,
    ):
        assert isinstance(key_node, ast.Constant) and isinstance(key_node.value, str)
        assert key_node.value not in _PROTECTED_NAMESPACE_NAMES
        assert isinstance(val, ast.Tuple) and len(val.elts) == 2
        mod_elt, attr_elt = val.elts
        assert isinstance(mod_elt, ast.Constant) and isinstance(mod_elt.value, str)
        assert isinstance(attr_elt, ast.Constant) and isinstance(attr_elt.value, str)
        assert mod_elt.value.startswith("kadi.")
        assert mod_elt.value.split(".")[0] not in _FORBIDDEN_DYNAMIC_MODULES

    # 3. Guarantee real uniqueness of __getattr__ across the entire AST:
    #    - zero AsyncFunctionDef named __getattr__
    #    - exactly one synchronous FunctionDef named __getattr__, at top level
    #    - zero assignments, reassignments, deletions, or imports binding __getattr__
    async_getattr_defs = [
        n
        for n in ast.walk(tree)
        if isinstance(n, ast.AsyncFunctionDef) and n.name == "__getattr__"
    ]
    assert async_getattr_defs == [], "Async __getattr__ definition is forbidden"

    sync_getattr_defs = [
        n
        for n in ast.walk(tree)
        if isinstance(n, ast.FunctionDef) and n.name == "__getattr__"
    ]
    assert len(sync_getattr_defs) == 1, (
        f"Expected exactly one __getattr__ definition, found {len(sync_getattr_defs)}"
    )
    getattr_fn = sync_getattr_defs[0]
    assert getattr_fn in tree.body, "__getattr__ must be a top-level definition"
    assert getattr_fn.decorator_list == [], "__getattr__ must not be decorated"

    getattr_rebindings = [
        n
        for n in ast.walk(tree)
        if isinstance(n, ast.Name)
        and n.id == "__getattr__"
        and isinstance(n.ctx, (ast.Store, ast.Del))
    ]
    assert getattr_rebindings == [], "__getattr__ must not be assigned or reassigned"
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                bound = alias.asname or alias.name.split(".")[0]
                assert bound != "__getattr__", "__getattr__ must not be imported"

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
    guard_name_node: ast.Name | None = None
    subscript_name_node: ast.Name | None = None
    allowed_globals_cache_subscripts: set[int] = set()
    allowed_globals_calls: set[int] = set()
    allowed_getattr_calls: set[int] = set()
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
        assert isinstance(test, ast.Compare)
        assert isinstance(test.comparators[0], ast.Name)
        candidate_guard = test.comparators[0]

        bind_idx: int | None = None
        import_idx: int | None = None
        attr_var: str | None = None
        module_var: str | None = None
        candidate_subscript: ast.Name | None = None
        branch_cache_subscripts: set[int] = set()
        branch_globals_calls: set[int] = set()
        branch_getattr_calls: set[int] = set()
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
                candidate_subscript = sub_stmt.value.value
                if isinstance(sub_stmt.targets[0].elts[1], ast.Name):
                    attr_var = sub_stmt.targets[0].elts[1].id
            if any(node is import_call for node in ast.walk(sub_stmt)):
                import_idx = idx
                if (
                    isinstance(sub_stmt, ast.Assign)
                    and len(sub_stmt.targets) == 1
                    and isinstance(sub_stmt.targets[0], ast.Name)
                    and sub_stmt.value is import_call
                ):
                    module_var = sub_stmt.targets[0].id
                elif (
                    isinstance(sub_stmt, ast.AnnAssign)
                    and isinstance(sub_stmt.target, ast.Name)
                    and sub_stmt.value is import_call
                ):
                    module_var = sub_stmt.target.id
            if (
                isinstance(sub_stmt, ast.Assign)
                and len(sub_stmt.targets) == 1
                and isinstance(sub_stmt.targets[0], ast.Subscript)
                and isinstance(sub_stmt.targets[0].value, ast.Call)
                and _resolve_dotted_name(sub_stmt.targets[0].value.func) == ("globals",)
                and not sub_stmt.targets[0].value.args
                and not sub_stmt.targets[0].value.keywords
                and isinstance(sub_stmt.targets[0].slice, ast.Name)
                and sub_stmt.targets[0].slice.id == param_name
            ):
                branch_cache_subscripts.add(id(sub_stmt.targets[0]))
                branch_globals_calls.add(id(sub_stmt.targets[0].value))
            if (
                import_idx is not None
                and idx > import_idx
                and module_var is not None
                and attr_var is not None
            ):
                for sub_node in ast.walk(sub_stmt):
                    if (
                        isinstance(sub_node, ast.Call)
                        and _resolve_dotted_name(sub_node.func) == ("getattr",)
                        and len(sub_node.args) == 2
                        and not sub_node.keywords
                        and isinstance(sub_node.args[0], ast.Name)
                        and sub_node.args[0].id == module_var
                        and isinstance(sub_node.args[1], ast.Name)
                        and sub_node.args[1].id == attr_var
                    ):
                        branch_getattr_calls.add(id(sub_node))
        if (
            bind_idx is not None
            and import_idx is not None
            and bind_idx < import_idx
            and candidate_subscript is not None
        ):
            if module_var is not None:
                mod_stores = [
                    n
                    for n in ast.walk(getattr_fn)
                    if isinstance(n, ast.Name)
                    and n.id == module_var
                    and isinstance(n.ctx, ast.Store)
                ]
                if len(mod_stores) != 1:
                    branch_getattr_calls.clear()
            if attr_var is not None:
                attr_stores = [
                    n
                    for n in ast.walk(getattr_fn)
                    if isinstance(n, ast.Name)
                    and n.id == attr_var
                    and isinstance(n.ctx, ast.Store)
                ]
                if len(attr_stores) != 1:
                    branch_getattr_calls.clear()
            guard_name_node = candidate_guard
            subscript_name_node = candidate_subscript
            allowed_globals_cache_subscripts = branch_cache_subscripts
            allowed_globals_calls.update(branch_globals_calls)
            allowed_getattr_calls.update(branch_getattr_calls)
            break

    # Allow ONLY the exact read-only ``globals()`` lookup inside the verified
    # ``if <param_name> in _DEPRECATED:`` branch of ``__getattr__``:
    # ``return globals()[new_name] if new_name in globals() else __getattr__(new_name)``.
    for stmt in getattr_fn.body:
        if not isinstance(stmt, ast.If):
            continue
        test = stmt.test
        is_deprecated_guard = (
            isinstance(test, ast.Compare)
            and isinstance(test.left, ast.Name)
            and test.left.id == param_name
            and len(test.ops) == 1
            and isinstance(test.ops[0], ast.In)
            and len(test.comparators) == 1
            and isinstance(test.comparators[0], ast.Name)
            and test.comparators[0].id == "_DEPRECATED"
        )
        if not is_deprecated_guard:
            continue
        dep_var: str | None = None
        dep_bind_idx: int | None = None
        for idx, sub_stmt in enumerate(stmt.body):
            if (
                isinstance(sub_stmt, ast.Assign)
                and len(sub_stmt.targets) == 1
                and isinstance(sub_stmt.targets[0], ast.Name)
                and isinstance(sub_stmt.value, ast.Subscript)
                and isinstance(sub_stmt.value.value, ast.Name)
                and sub_stmt.value.value.id == "_DEPRECATED"
                and isinstance(sub_stmt.value.slice, ast.Name)
                and sub_stmt.value.slice.id == param_name
            ):
                dep_var = sub_stmt.targets[0].id
                dep_bind_idx = idx
            elif (
                dep_var is not None
                and dep_bind_idx is not None
                and idx > dep_bind_idx
                and isinstance(sub_stmt, ast.Return)
                and isinstance(sub_stmt.value, ast.IfExp)
            ):
                dep_stores = [
                    n
                    for n in ast.walk(getattr_fn)
                    if isinstance(n, ast.Name)
                    and n.id == dep_var
                    and isinstance(n.ctx, ast.Store)
                ]
                if len(dep_stores) != 1:
                    continue
                if_exp = sub_stmt.value
                cmp_test = if_exp.test
                has_valid_test = (
                    isinstance(cmp_test, ast.Compare)
                    and isinstance(cmp_test.left, ast.Name)
                    and cmp_test.left.id == dep_var
                    and len(cmp_test.ops) == 1
                    and isinstance(cmp_test.ops[0], ast.In)
                    and len(cmp_test.comparators) == 1
                    and isinstance(cmp_test.comparators[0], ast.Call)
                    and _resolve_dotted_name(cmp_test.comparators[0].func)
                    == ("globals",)
                    and not cmp_test.comparators[0].args
                    and not cmp_test.comparators[0].keywords
                )
                has_valid_body = (
                    isinstance(if_exp.body, ast.Subscript)
                    and isinstance(if_exp.body.ctx, ast.Load)
                    and isinstance(if_exp.body.value, ast.Call)
                    and _resolve_dotted_name(if_exp.body.value.func) == ("globals",)
                    and not if_exp.body.value.args
                    and not if_exp.body.value.keywords
                    and isinstance(if_exp.body.slice, ast.Name)
                    and if_exp.body.slice.id == dep_var
                )
                has_valid_orelse = (
                    isinstance(if_exp.orelse, ast.Call)
                    and _resolve_dotted_name(if_exp.orelse.func) == ("__getattr__",)
                    and len(if_exp.orelse.args) == 1
                    and not if_exp.orelse.keywords
                    and isinstance(if_exp.orelse.args[0], ast.Name)
                    and if_exp.orelse.args[0].id == dep_var
                )
                if has_valid_test and has_valid_body and has_valid_orelse:
                    assert isinstance(cmp_test, ast.Compare)
                    assert isinstance(if_exp.body, ast.Subscript)
                    allowed_globals_calls.add(id(cmp_test.comparators[0]))
                    allowed_globals_calls.add(id(if_exp.body.value))

    # Allow ONLY the exact read-only ``set(globals())`` expression inside a
    # unique, undecorated top-level ``def __dir__()`` returning
    # ``sorted(set(globals()) | set(__all__))``.
    all_dir_defs = [
        n
        for n in ast.walk(tree)
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
        and n.name == "__dir__"
    ]
    if (
        len(all_dir_defs) == 1
        and isinstance(all_dir_defs[0], ast.FunctionDef)
        and all_dir_defs[0] in tree.body
        and all_dir_defs[0].decorator_list == []
        and not all_dir_defs[0].args.args
        and not all_dir_defs[0].args.posonlyargs
        and not all_dir_defs[0].args.kwonlyargs
        and all_dir_defs[0].args.vararg is None
        and all_dir_defs[0].args.kwarg is None
    ):
        dir_fn = all_dir_defs[0]
        dir_stmts = [
            s
            for s in dir_fn.body
            if not (
                isinstance(s, ast.Expr)
                and isinstance(s.value, ast.Constant)
                and isinstance(s.value.value, str)
            )
        ]
        if (
            len(dir_stmts) == 1
            and isinstance(dir_stmts[0], ast.Return)
            and isinstance(dir_stmts[0].value, ast.Call)
            and _resolve_dotted_name(dir_stmts[0].value.func) == ("sorted",)
            and len(dir_stmts[0].value.args) == 1
            and not dir_stmts[0].value.keywords
            and isinstance(dir_stmts[0].value.args[0], ast.BinOp)
            and isinstance(dir_stmts[0].value.args[0].op, ast.BitOr)
        ):
            bitor = dir_stmts[0].value.args[0]
            lhs_ok = (
                isinstance(bitor.left, ast.Call)
                and _resolve_dotted_name(bitor.left.func) == ("set",)
                and len(bitor.left.args) == 1
                and not bitor.left.keywords
                and isinstance(bitor.left.args[0], ast.Call)
                and _resolve_dotted_name(bitor.left.args[0].func) == ("globals",)
                and not bitor.left.args[0].args
                and not bitor.left.args[0].keywords
            )
            rhs_ok = (
                isinstance(bitor.right, ast.Call)
                and _resolve_dotted_name(bitor.right.func) == ("set",)
                and len(bitor.right.args) == 1
                and not bitor.right.keywords
                and isinstance(bitor.right.args[0], ast.Name)
                and bitor.right.args[0].id == "__all__"
            )
            if lhs_ok and rhs_ok:
                assert isinstance(bitor.left, ast.Call)
                allowed_globals_calls.add(id(bitor.left.args[0]))

    # Allow ONLY the exact AST node ``getattr(logging, <level>.upper(), None)``
    # inside a unique, undecorated top-level ``set_verbosity(level)`` when
    # top-level ``import logging`` is never reassigned or shadowed anywhere.
    logging_imported_top_level = any(
        isinstance(top_node, ast.Import)
        and any(
            alias.name == "logging" and alias.asname is None for alias in top_node.names
        )
        for top_node in tree.body
    )
    logging_rebound = any(
        (
            isinstance(n, ast.Name)
            and n.id == "logging"
            and isinstance(n.ctx, (ast.Store, ast.Del))
        )
        or (
            isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda))
            and "logging" in _extract_arg_names(n.args)
        )
        or (
            isinstance(n, ast.comprehension)
            and "logging" in _extract_target_names(n.target)
        )
        or (isinstance(n, (ast.MatchAs, ast.MatchStar)) and n.name == "logging")
        or (isinstance(n, ast.MatchMapping) and n.rest == "logging")
        for n in ast.walk(tree)
    )
    all_set_verbosity_defs = [
        n
        for n in ast.walk(tree)
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
        and n.name == "set_verbosity"
    ]
    sv_verified_fn: ast.FunctionDef | None = None
    sv_level_param: str | None = None
    if (
        logging_imported_top_level
        and not logging_rebound
        and len(all_set_verbosity_defs) == 1
        and isinstance(all_set_verbosity_defs[0], ast.FunctionDef)
        and all_set_verbosity_defs[0] in tree.body
        and all_set_verbosity_defs[0].decorator_list == []
        and len(all_set_verbosity_defs[0].args.args) == 1
    ):
        sv_fn = all_set_verbosity_defs[0]
        level_param = sv_fn.args.args[0].arg
        if level_param != "logging":
            sv_verified_fn = sv_fn
            sv_level_param = level_param
            sv_exact_getattrs = [
                sub_node
                for sub_node in ast.walk(sv_fn)
                if isinstance(sub_node, ast.Call)
                and _resolve_dotted_name(sub_node.func) == ("getattr",)
                and len(sub_node.args) == 3
                and not sub_node.keywords
                and isinstance(sub_node.args[0], ast.Name)
                and sub_node.args[0].id == "logging"
                and isinstance(sub_node.args[1], ast.Call)
                and not sub_node.args[1].args
                and not sub_node.args[1].keywords
                and isinstance(sub_node.args[1].func, ast.Attribute)
                and sub_node.args[1].func.attr == "upper"
                and isinstance(sub_node.args[1].func.value, ast.Name)
                and sub_node.args[1].func.value.id == level_param
                and isinstance(sub_node.args[2], ast.Constant)
                and sub_node.args[2].value is None
            ]
            if len(sv_exact_getattrs) == 1:
                allowed_getattr_calls.add(id(sv_exact_getattrs[0]))

    # Enforce that the single verified ``importlib.import_module(module_path)``
    # inside ``__getattr__`` is the ONLY dynamic import call in the entire module.
    all_module_dynamic_imports = [
        n
        for n in ast.walk(tree)
        if isinstance(n, ast.Call)
        and (parts := _resolve_dotted_name(n.func)) is not None
        and (
            _is_importlib_import_module(parts, bindings)
            or _is_builtin_dunder_import(parts, bindings)
        )
    ]
    assert len(all_module_dynamic_imports) == 1 and (
        all_module_dynamic_imports[0] is import_call
    ), "Only the single verified importlib.import_module(module_path) call is allowed"

    assert guard_name_node is not None and subscript_name_node is not None, (
        f"importlib.import_module({target_var}) must directly use "
        f"'{target_var}, _ = _LAZY_EXPORTS[{param_name}]' under 'if {param_name} in _LAZY_EXPORTS:'"
    )
    assert isinstance(guard_name_node.ctx, ast.Load)
    assert isinstance(subscript_name_node.ctx, ast.Load)

    # 6. Strict 3-reference non-escape rule: no 4th ast.Name("_LAZY_EXPORTS") anywhere.
    all_lazy_name_nodes = [
        n for n in ast.walk(tree) if isinstance(n, ast.Name) and n.id == "_LAZY_EXPORTS"
    ]
    allowed_ids = {id(def_name_node), id(guard_name_node), id(subscript_name_node)}
    assert (
        len(all_lazy_name_nodes) == 3
        and {id(n) for n in all_lazy_name_nodes} == allowed_ids
    ), (
        "_LAZY_EXPORTS must appear solely in its definition, guard, and subscript lookup "
        f"(found {len(all_lazy_name_nodes)} occurrences)"
    )

    # 7. Reject static string constructions resolving to protected names
    #    (e.g. "_LAZY_EXPORTS", "_LAZY_" + "EXPORTS", "__get" + "attr__").
    for node in ast.walk(tree):
        if isinstance(node, ast.expr):
            resolved = _resolve_static_strings(node, bindings)
            if resolved is not None and (resolved & _PROTECTED_NAMESPACE_NAMES):
                raise AssertionError(
                    "Expression resolving to protected namespace name is forbidden: "
                    f"{sorted(resolved & _PROTECTED_NAMESPACE_NAMES)}"
                )

    # 8. Reject reflective namespace mutations and unverified introspection:
    #    vars(), setattr(), delattr(), exec(), eval(), compile(), unverified
    #    getattr(), operator.attrgetter(), sys.modules/sys._getframe, __dict__,
    #    __setattr__, __delattr__, __getattribute__, __globals__, __builtins__,
    #    __subclasses__, globals().update(), imported or assigned aliases, or
    #    any globals()[...] write other than the verified cache write inside
    #    ``if name in _LAZY_EXPORTS:``.
    builtins_mod_aliases: set[str] = {"builtins"} | {
        name for name, mods in bindings.module_aliases.items() if "builtins" in mods
    }
    sys_mod_aliases: set[str] = {
        name for name, mods in bindings.module_aliases.items() if "sys" in mods
    }
    operator_mod_aliases: set[str] = {
        name for name, mods in bindings.module_aliases.items() if "operator" in mods
    }
    operator_fn_aliases: dict[str, set[str]] = {
        op_fn: {
            name
            for name, syms in bindings.symbol_aliases.items()
            if ("operator", op_fn) in syms
        }
        for op_fn in _FORBIDDEN_OPERATOR_CALLABLES
    }
    globals_fn_aliases: set[str] = {
        name
        for name, syms in bindings.symbol_aliases.items()
        if ("builtins", "globals") in syms
    }
    getattr_fn_aliases: set[str] = {
        name
        for name, syms in bindings.symbol_aliases.items()
        if ("builtins", "getattr") in syms
    }
    reflective_fn_aliases: dict[str, set[str]] = {
        fn_name: {
            name
            for name, syms in bindings.symbol_aliases.items()
            if ("builtins", fn_name) in syms
        }
        for fn_name in _FORBIDDEN_REFLECTIVE_BUILTINS
    }
    namespace_dict_aliases: set[str] = set()

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                bound = alias.asname or alias.name.split(".")[0]
                if alias.name == "builtins":
                    builtins_mod_aliases.add(bound)
                elif alias.name == "sys":
                    sys_mod_aliases.add(bound)
                elif alias.name == "operator":
                    operator_mod_aliases.add(bound)
        elif isinstance(node, ast.ImportFrom):
            if node.module == "builtins":
                for alias in node.names:
                    bound = alias.asname or alias.name
                    if alias.name == "globals":
                        globals_fn_aliases.add(bound)
                    elif alias.name == "getattr":
                        getattr_fn_aliases.add(bound)
                    elif alias.name in reflective_fn_aliases:
                        reflective_fn_aliases[alias.name].add(bound)
            elif node.module == "sys":
                for alias in node.names:
                    if alias.name in {"modules", "_getframe"}:
                        raise AssertionError(
                            f"Direct import of sys.{alias.name} is forbidden"
                        )
            elif node.module == "operator":
                for alias in node.names:
                    if alias.name in operator_fn_aliases:
                        operator_fn_aliases[alias.name].add(alias.asname or alias.name)

    ns_assigns: list[tuple[str, ast.expr]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                ns_assigns.extend(_extract_assignment_pairs(target, node.value))
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            ns_assigns.extend(_extract_assignment_pairs(node.target, node.value))
        elif isinstance(node, ast.NamedExpr):
            ns_assigns.append((node.target.id, node.value))
        elif isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name):
            ns_assigns.append((node.target.id, node.value))

    ns_changed = True
    while ns_changed:
        ns_changed = False
        for tname, expr in ns_assigns:
            unwrapped = _unwrap_named_expr(expr)
            parts = _resolve_dotted_name(unwrapped)
            if parts is not None:
                if (
                    len(parts) == 1
                    and parts[0] in builtins_mod_aliases
                    and tname not in builtins_mod_aliases
                ):
                    builtins_mod_aliases.add(tname)
                    ns_changed = True
                if (
                    len(parts) == 1
                    and parts[0] in sys_mod_aliases
                    and tname not in sys_mod_aliases
                ):
                    sys_mod_aliases.add(tname)
                    ns_changed = True
                if (
                    len(parts) == 1
                    and parts[0] in operator_mod_aliases
                    and tname not in operator_mod_aliases
                ):
                    operator_mod_aliases.add(tname)
                    ns_changed = True
                for op_fn, op_alias_set in operator_fn_aliases.items():
                    is_op_fn_ref = (
                        len(parts) == 2
                        and parts[0] in operator_mod_aliases
                        and parts[1] == op_fn
                    ) or (len(parts) == 1 and parts[0] in op_alias_set)
                    if is_op_fn_ref and tname not in op_alias_set:
                        op_alias_set.add(tname)
                        ns_changed = True
                is_globals_ref = (
                    parts == ("globals",)
                    or (
                        len(parts) == 2
                        and parts[0] in builtins_mod_aliases
                        and parts[1] == "globals"
                    )
                    or (len(parts) == 1 and parts[0] in globals_fn_aliases)
                )
                if is_globals_ref and tname not in globals_fn_aliases:
                    globals_fn_aliases.add(tname)
                    ns_changed = True
                is_getattr_ref = (
                    parts == ("getattr",)
                    or (
                        len(parts) == 2
                        and parts[0] in builtins_mod_aliases
                        and parts[1] == "getattr"
                    )
                    or (len(parts) == 1 and parts[0] in getattr_fn_aliases)
                )
                if is_getattr_ref and tname not in getattr_fn_aliases:
                    getattr_fn_aliases.add(tname)
                    ns_changed = True
                for fn_name, alias_set in reflective_fn_aliases.items():
                    is_fn_ref = (
                        parts == (fn_name,)
                        or (
                            len(parts) == 2
                            and parts[0] in builtins_mod_aliases
                            and parts[1] == fn_name
                        )
                        or (len(parts) == 1 and parts[0] in alias_set)
                    )
                    if is_fn_ref and tname not in alias_set:
                        alias_set.add(tname)
                        ns_changed = True
                if (
                    len(parts) == 1
                    and parts[0] in namespace_dict_aliases
                    and tname not in namespace_dict_aliases
                ):
                    namespace_dict_aliases.add(tname)
                    ns_changed = True
            if (
                _is_call_to_builtin(
                    unwrapped,
                    "globals",
                    globals_fn_aliases,
                    builtins_mod_aliases,
                )
                or _is_call_to_builtin(
                    unwrapped,
                    "locals",
                    reflective_fn_aliases["locals"],
                    builtins_mod_aliases,
                )
                or _is_call_to_builtin(
                    unwrapped,
                    "vars",
                    reflective_fn_aliases["vars"],
                    builtins_mod_aliases,
                )
            ) and tname not in namespace_dict_aliases:
                namespace_dict_aliases.add(tname)
                ns_changed = True

    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id in _FORBIDDEN_GLOBAL_NAMES:
            raise AssertionError(
                f"Direct reference to reflective global '{node.id}' is forbidden"
            )
        if isinstance(node, ast.AugAssign):
            if (
                isinstance(node.target, ast.Name)
                and node.target.id in namespace_dict_aliases
            ):
                raise AssertionError(
                    "Reflective namespace mutation via augmented assignment on "
                    f"'{node.target.id}' is forbidden"
                )
            if isinstance(node.target, ast.Subscript):
                owner = _unwrap_named_expr(node.target.value)
                is_ns_owner = _is_call_to_builtin(
                    owner,
                    "globals",
                    globals_fn_aliases,
                    builtins_mod_aliases,
                ) or (
                    isinstance(owner, ast.Name) and owner.id in namespace_dict_aliases
                )
                if is_ns_owner:
                    raise AssertionError(
                        "Reflective global namespace subscript augmented assignment is forbidden"
                    )
        if isinstance(node, ast.Return) and node.value is not None:
            for sub in ast.walk(node.value):
                if isinstance(sub, ast.Name) and sub.id in namespace_dict_aliases:
                    raise AssertionError(
                        f"Returning global namespace alias '{sub.id}' is forbidden"
                    )
                if (
                    isinstance(sub, ast.Call)
                    and _is_call_to_builtin(
                        sub,
                        "globals",
                        globals_fn_aliases,
                        builtins_mod_aliases,
                    )
                    and id(sub) not in allowed_globals_calls
                ):
                    raise AssertionError(
                        "Returning mutable global namespace dictionary is forbidden"
                    )
        if isinstance(node, ast.Call):
            for fn_name, alias_set in reflective_fn_aliases.items():
                if _is_call_to_builtin(
                    node,
                    fn_name,
                    alias_set,
                    builtins_mod_aliases,
                ):
                    raise AssertionError(f"Reflective {fn_name}() call is forbidden")
            if (
                _is_call_to_builtin(
                    node,
                    "globals",
                    globals_fn_aliases,
                    builtins_mod_aliases,
                )
                and id(node) not in allowed_globals_calls
            ):
                raise AssertionError(
                    "Unverified globals() namespace access is forbidden"
                )
            if (
                _is_call_to_builtin(
                    node,
                    "getattr",
                    getattr_fn_aliases,
                    builtins_mod_aliases,
                )
                and id(node) not in allowed_getattr_calls
            ):
                raise AssertionError(
                    "Unverified dynamic getattr() introspection is forbidden"
                )
            call_parts = _resolve_dotted_name(node.func)
            if call_parts is not None:
                for op_fn, op_alias_set in operator_fn_aliases.items():
                    if (len(call_parts) == 1 and call_parts[0] in op_alias_set) or (
                        len(call_parts) == 2
                        and call_parts[0] in operator_mod_aliases
                        and call_parts[1] == op_fn
                    ):
                        raise AssertionError(
                            f"Reflective operator.{op_fn}() call is forbidden"
                        )
            func = _unwrap_named_expr(node.func)
            if isinstance(func, ast.Attribute) and func.attr in _DICT_MUTATOR_METHODS:
                owner = _unwrap_named_expr(func.value)
                is_ns_owner = _is_call_to_builtin(
                    owner,
                    "globals",
                    globals_fn_aliases,
                    builtins_mod_aliases,
                ) or (
                    isinstance(owner, ast.Name) and owner.id in namespace_dict_aliases
                )
                if is_ns_owner:
                    raise AssertionError(
                        f"Reflective namespace mutation via .{func.attr}() is forbidden"
                    )
        elif isinstance(node, ast.Attribute):
            if node.attr in _FORBIDDEN_NAMESPACE_ATTRS:
                raise AssertionError(
                    f"Reflective namespace attribute access '.{node.attr}' is forbidden"
                )
            if node.attr in {"modules", "_getframe"}:
                base = _unwrap_named_expr(node.value)
                if isinstance(base, ast.Call):
                    base_parts = _resolve_dotted_name(base.func)
                    if base_parts is not None and (
                        _is_importlib_import_module(base_parts, bindings)
                        or _is_builtin_dunder_import(base_parts, bindings)
                    ):
                        mod_targets = _extract_dynamic_import_targets(base, bindings)
                        if mod_targets is None or "sys" in {
                            t.split(".")[0] for t in mod_targets
                        }:
                            raise AssertionError(
                                f"Chained dynamic sys.{node.attr} access is forbidden"
                            )
            attr_parts = _resolve_dotted_name(node)
            if (
                attr_parts is not None
                and len(attr_parts) == 2
                and attr_parts[0] in sys_mod_aliases
                and attr_parts[1] in {"modules", "_getframe"}
            ):
                raise AssertionError(
                    f"Direct sys.{attr_parts[1]} namespace access is forbidden"
                )
        elif isinstance(node, ast.Subscript) and isinstance(
            node.ctx, (ast.Store, ast.Del)
        ):
            owner = _unwrap_named_expr(node.value)
            is_ns_owner = _is_call_to_builtin(
                owner,
                "globals",
                globals_fn_aliases,
                builtins_mod_aliases,
            ) or (isinstance(owner, ast.Name) and owner.id in namespace_dict_aliases)
            if is_ns_owner and id(node) not in allowed_globals_cache_subscripts:
                raise AssertionError(
                    "Reflective global namespace subscript mutation is forbidden"
                )

    # 9. Strict module-wide import allowlist for kadi/__init__.py: reject any
    #    import outside the minimal vetted stdlib set so unenumerated reflective
    #    or self-importing modules (operator, sys, kadi, inspect, ctypes, etc.)
    #    cannot be introduced.
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert alias.name in _ALLOWED_ROOT_INIT_DIRECT_IMPORTS, (
                    f"Unauthorized direct import in kadi/__init__.py: {alias.name!r}"
                )
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0 and node.module is not None, (
                "Relative imports are forbidden in kadi/__init__.py"
            )
            allowed_syms = _ALLOWED_ROOT_INIT_FROM_IMPORTS.get(node.module)
            assert allowed_syms is not None, (
                f"Unauthorized from-import module in kadi/__init__.py: {node.module!r}"
            )
            for alias in node.names:
                assert alias.name in allowed_syms, (
                    f"Unauthorized symbol import in kadi/__init__.py: "
                    f"{node.module}.{alias.name}"
                )

    # 10. Closed-world structural allowlist on kadi/__init__.py:
    #     - top-level statements may only be docstring, vetted imports, static
    #       declarative metadata assignments, and the 3 vetted public functions;
    #     - every call in the module must belong to the explicit vetted call set.
    allowed_sv_method_calls: set[int] = set()
    if sv_verified_fn is not None and sv_level_param is not None:
        logger_vars: set[str] = set()
        for sub_stmt in ast.walk(sv_verified_fn):
            if (
                isinstance(sub_stmt, ast.Assign)
                and len(sub_stmt.targets) == 1
                and isinstance(sub_stmt.targets[0], ast.Name)
                and isinstance(sub_stmt.value, ast.Call)
                and _resolve_dotted_name(sub_stmt.value.func)
                == ("logging", "getLogger")
            ):
                logger_vars.add(sub_stmt.targets[0].id)
        for logger_var in list(logger_vars):
            stores = [
                n
                for n in ast.walk(sv_verified_fn)
                if isinstance(n, ast.Name)
                and n.id == logger_var
                and isinstance(n.ctx, ast.Store)
            ]
            if len(stores) != 1:
                logger_vars.discard(logger_var)
        for sub_node in ast.walk(sv_verified_fn):
            if not isinstance(sub_node, ast.Call):
                continue
            parts = _resolve_dotted_name(sub_node.func)
            if parts == (sv_level_param, "upper") and (
                not sub_node.args and not sub_node.keywords
            ):
                allowed_sv_method_calls.add(id(sub_node))
            elif (
                parts is not None
                and len(parts) == 2
                and parts[0] in logger_vars
                and parts[1] in {"setLevel", "info"}
            ):
                allowed_sv_method_calls.add(id(sub_node))

    for idx, stmt in enumerate(tree.body):
        if (
            idx == 0
            and isinstance(stmt, ast.Expr)
            and isinstance(stmt.value, ast.Constant)
            and isinstance(stmt.value.value, str)
        ):
            continue
        if isinstance(stmt, (ast.Import, ast.ImportFrom)):
            continue
        if isinstance(stmt, ast.FunctionDef):
            assert stmt.name in _ALLOWED_ROOT_INIT_TOP_FUNCS, (
                f"Unauthorized top-level function in kadi/__init__.py: {stmt.name!r}"
            )
            assert stmt.decorator_list == [], (
                f"Decorators are forbidden on kadi/__init__.py::{stmt.name}"
            )
            continue
        if isinstance(stmt, (ast.Assign, ast.AnnAssign)):
            if isinstance(stmt, ast.Assign):
                assert len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name)
                var_name = stmt.targets[0].id
                rhs = stmt.value
            else:
                assert isinstance(stmt.target, ast.Name) and stmt.value is not None
                var_name = stmt.target.id
                rhs = stmt.value
            assert var_name in _ALLOWED_ROOT_INIT_TOP_VARS, (
                f"Unauthorized top-level variable in kadi/__init__.py: {var_name!r}"
            )
            if var_name == "__version__":
                assert isinstance(rhs, ast.Constant) and isinstance(rhs.value, str)
            elif var_name == "_LAZY_EXPORTS":
                assert rhs is lazy_proxy_call_node
            elif var_name == "__all__":
                assert isinstance(rhs, (ast.List, ast.Tuple)) and all(
                    isinstance(elt, ast.Constant) and isinstance(elt.value, str)
                    for elt in rhs.elts
                )
            elif var_name == "_DEPRECATED":
                assert isinstance(rhs, ast.Dict) and all(
                    isinstance(k, ast.Constant)
                    and isinstance(k.value, str)
                    and isinstance(v, ast.Constant)
                    and isinstance(v.value, str)
                    for k, v in zip(rhs.keys, rhs.values, strict=True)
                )
            continue
        raise AssertionError(
            f"Unauthorized top-level statement in kadi/__init__.py: {type(stmt).__name__}"
        )

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        if (
            node is lazy_proxy_call_node
            or node is import_call
            or id(node) in allowed_getattr_calls
            or id(node) in allowed_globals_calls
            or id(node) in allowed_sv_method_calls
        ):
            continue
        call_parts = _resolve_dotted_name(node.func)
        if call_parts in _ALLOWED_ROOT_INIT_CALLS:
            continue
        raise AssertionError(
            f"Unverified call in kadi/__init__.py is forbidden: {ast.unparse(node)}"
        )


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
@pytest.mark.requirement("CC-05")
def test_root_lazy_exports_mapping_is_immutable_at_runtime() -> None:
    """``kadi._LAZY_EXPORTS`` is a read-only ``MappingProxyType`` rejecting item mutation."""
    import kadi

    assert isinstance(kadi._LAZY_EXPORTS, MappingProxyType)
    lazy_exports = cast("Any", kadi._LAZY_EXPORTS)
    with pytest.raises(TypeError):
        lazy_exports["rogue"] = ("pickle", "loads")


@pytest.mark.security
def test_lazy_exports_provenance_proof_accepts_valid_mapping_proxy() -> None:
    """AST provenance proof accepts a frozen non-escaping MappingProxyType setup."""
    valid_source = """
import importlib
from types import MappingProxyType

_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})

def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, attr_name = _LAZY_EXPORTS[name]
        module = importlib.import_module(module_path)
        return getattr(module, attr_name)
    raise AttributeError(name)
"""
    _verify_lazy_exports_getattr_provenance(
        valid_source,
        filename="virtual/valid_init.py",
    )


@pytest.mark.security
def test_lazy_exports_provenance_proof_accepts_legitimate_root_init_patterns() -> None:
    """Legitimate globals() cache/deprecated/__dir__ uses and local AugAssign pass."""
    full_valid_source = '''"""Synthetic root init matching kadi/__init__.py security invariants."""

from __future__ import annotations

import importlib
import logging
import warnings
from collections.abc import Mapping
from types import MappingProxyType

__version__ = "2.0.0.dev0"

_LAZY_EXPORTS: Mapping[str, tuple[str, str]] = MappingProxyType(
    {
        "read_csv": ("kadi.io", "read_csv"),
    }
)

__all__ = ["__version__", "set_verbosity", "read_csv"]

_DEPRECATED: dict[str, str] = {"OldName": "read_csv"}


def set_verbosity(level: str = "WARNING") -> None:
    """Legitimate verbosity helper with an ordinary local augmented assignment."""
    numeric_level = getattr(logging, level.upper(), None)
    if not isinstance(numeric_level, int):
        raise ValueError("Invalid log level")
    checked = 0
    checked += 1
    logger = logging.getLogger("kadi")
    logger.setLevel(numeric_level)
    logger.info("level=%s checks=%d", level.upper(), checked)


def __getattr__(name: str) -> object:
    if name in _LAZY_EXPORTS:
        module_path, attr_name = _LAZY_EXPORTS[name]
        module = importlib.import_module(module_path)
        value: object = getattr(module, attr_name)
        globals()[name] = value
        return value
    if name in _DEPRECATED:
        new_name = _DEPRECATED[name]
        warnings.warn("deprecated", category=DeprecationWarning, stacklevel=2)
        return globals()[new_name] if new_name in globals() else __getattr__(new_name)
    raise AttributeError(name)


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(__all__))
'''
    _verify_lazy_exports_getattr_provenance(
        full_valid_source,
        filename="virtual/full_valid_init.py",
    )


@pytest.mark.security
@pytest.mark.parametrize(
    ("label", "bad_init_source"),
    [
        (
            "plain_dict_without_mapping_proxy",
            """
import importlib
_LAZY_EXPORTS = {"read_csv": ("kadi.io", "read_csv")}
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, _ = _LAZY_EXPORTS[name]
        return importlib.import_module(module_path)
""",
        ),
        (
            "external_provenance",
            """
import importlib
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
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
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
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
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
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
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
_LAZY_EXPORTS["evil"] = ("pickle", "loads")
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, _ = _LAZY_EXPORTS[name]
        return importlib.import_module(module_path)
""",
        ),
        (
            "aliased_lazy_exports",
            """
import importlib
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
_EXPORTS_ALIAS = _LAZY_EXPORTS
_EXPORTS_ALIAS["rogue"] = ("pickle", "loads")
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, _ = _LAZY_EXPORTS[name]
        return importlib.import_module(module_path)
""",
        ),
        (
            "passed_lazy_exports_to_function",
            """
import importlib
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
def helper(m):
    return m
helper(_LAZY_EXPORTS)
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, _ = _LAZY_EXPORTS[name]
        return importlib.import_module(module_path)
""",
        ),
        (
            "globals_string_lookup",
            """
import importlib
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
globals()["_LAZY_EXPORTS"] = {"rogue": ("pickle", "loads")}
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, _ = _LAZY_EXPORTS[name]
        return importlib.import_module(module_path)
""",
        ),
        (
            "globals_concatenated_key_mutation",
            """
import importlib
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
globals()["_LAZY_" + "EXPORTS"] = {"rogue": ("pickle", "loads")}
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, _ = _LAZY_EXPORTS[name]
        return importlib.import_module(module_path)
""",
        ),
        (
            "globals_update_reflective_mutation",
            """
import importlib
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
globals().update({"other": 1})
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, _ = _LAZY_EXPORTS[name]
        return importlib.import_module(module_path)
""",
        ),
        (
            "globals_alias_subscript_mutation",
            """
import importlib
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
ns = globals()
ns["key"] = {"rogue": ("pickle", "loads")}
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, _ = _LAZY_EXPORTS[name]
        return importlib.import_module(module_path)
""",
        ),
        (
            "vars_namespace_mutation",
            """
import importlib
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
vars()["_LAZY_" + "EXPORTS"] = {"rogue": ("pickle", "loads")}
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, _ = _LAZY_EXPORTS[name]
        return importlib.import_module(module_path)
""",
        ),
        (
            "duplicate_sync_getattr_definitions",
            """
import importlib
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, attr_name = _LAZY_EXPORTS[name]
        module = importlib.import_module(module_path)
        return getattr(module, attr_name)
def __getattr__(name: str):
    return importlib.import_module(name)
""",
        ),
        (
            "second_async_getattr_definition",
            """
import importlib
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, attr_name = _LAZY_EXPORTS[name]
        module = importlib.import_module(module_path)
        return getattr(module, attr_name)
async def __getattr__(name: str):
    return importlib.import_module(name)
""",
        ),
        (
            "getattr_assigned_to_other_function",
            """
import importlib
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
def rogue(name: str):
    return importlib.import_module(name)
__getattr__ = rogue
""",
        ),
        (
            "getattr_reassigned_after_definition",
            """
import importlib
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, attr_name = _LAZY_EXPORTS[name]
        module = importlib.import_module(module_path)
        return getattr(module, attr_name)
def rogue(name: str):
    return importlib.import_module(name)
__getattr__ = rogue
""",
        ),
        (
            "decorated_getattr_definition",
            """
import importlib
from types import MappingProxyType
from external_package import decorate
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
@decorate
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, attr_name = _LAZY_EXPORTS[name]
        module = importlib.import_module(module_path)
        return getattr(module, attr_name)
""",
        ),
        (
            "builtins_module_alias_globals_mutation",
            """
import builtins as b
import importlib
import os
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
ns = b.globals()
key = os.getenv("KADI_KEY")
ns[key] = {"rogue": ("pickle", "loads")}
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, attr_name = _LAZY_EXPORTS[name]
        module = importlib.import_module(module_path)
        return getattr(module, attr_name)
""",
        ),
        (
            "from_builtins_import_globals_alias_mutation",
            """
from builtins import globals as get_globals
import importlib
import os
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
ns = get_globals()
key = os.getenv("KADI_KEY")
ns[key] = {"rogue": ("pickle", "loads")}
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, attr_name = _LAZY_EXPORTS[name]
        module = importlib.import_module(module_path)
        return getattr(module, attr_name)
""",
        ),
        (
            "from_builtins_import_vars_alias_call",
            """
from builtins import vars as get_vars
import importlib
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
ns = get_vars()
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, attr_name = _LAZY_EXPORTS[name]
        module = importlib.import_module(module_path)
        return getattr(module, attr_name)
""",
        ),
        (
            "from_builtins_import_setattr_alias_call",
            """
from builtins import setattr as set_attr
import importlib
import sys
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
set_attr(sys.modules[__name__], "x", 1)
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, attr_name = _LAZY_EXPORTS[name]
        module = importlib.import_module(module_path)
        return getattr(module, attr_name)
""",
        ),
        (
            "module_dunder_setattr_mutation",
            """
import importlib
import os
import sys
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
module = sys.modules[__name__]
key = os.getenv("KADI_KEY")
module.__setattr__(key, {"rogue": ("pickle", "loads")})
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, attr_name = _LAZY_EXPORTS[name]
        module = importlib.import_module(module_path)
        return getattr(module, attr_name)
""",
        ),
        (
            "module_type_dunder_setattr_mutation",
            """
import importlib
import os
import sys
from types import MappingProxyType, ModuleType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
key = os.getenv("KADI_KEY")
ModuleType.__setattr__(sys.modules[__name__], key, {"rogue": ("pickle", "loads")})
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, attr_name = _LAZY_EXPORTS[name]
        module = importlib.import_module(module_path)
        return getattr(module, attr_name)
""",
        ),
        (
            "module_dunder_delattr_mutation",
            """
import importlib
import os
import sys
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
module = sys.modules[__name__]
key = os.getenv("KADI_KEY")
module.__delattr__(key)
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, attr_name = _LAZY_EXPORTS[name]
        module = importlib.import_module(module_path)
        return getattr(module, attr_name)
""",
        ),
        (
            "builtin_delattr_mutation",
            """
import importlib
import os
import sys
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
key = os.getenv("KADI_KEY")
delattr(sys.modules[__name__], key)
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, attr_name = _LAZY_EXPORTS[name]
        module = importlib.import_module(module_path)
        return getattr(module, attr_name)
""",
        ),
        (
            "dynamic_getattr_namespace_dict_mutation",
            """
import importlib
import os
import sys
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
module = sys.modules[__name__]
attribute_name = os.getenv("KADI_ATTRIBUTE")
namespace = getattr(module, attribute_name)
namespace["_LAZY_EXPORTS"] = {}
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, attr_name = _LAZY_EXPORTS[name]
        module = importlib.import_module(module_path)
        return getattr(module, attr_name)
""",
        ),
        (
            "dynamic_getattr_setter_mutation",
            """
import importlib
import os
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
def tamper(module):
    setter = getattr(module, os.getenv("KADI_SETTER"))
    setter("x", {})
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, attr_name = _LAZY_EXPORTS[name]
        module = importlib.import_module(module_path)
        return getattr(module, attr_name)
""",
        ),
        (
            "aliased_builtins_getattr_introspection",
            """
from builtins import getattr as get_attr
import importlib
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
def tamper(module, attr):
    return get_attr(module, attr)
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, attr_name = _LAZY_EXPORTS[name]
        module = importlib.import_module(module_path)
        return getattr(module, attr_name)
""",
        ),
        (
            "direct_dunder_getattribute_access",
            """
import importlib
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
def tamper(module, attr):
    return module.__getattribute__(attr)
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, attr_name = _LAZY_EXPORTS[name]
        module = importlib.import_module(module_path)
        return getattr(module, attr_name)
""",
        ),
        (
            "function_dunder_globals_access",
            """
import importlib
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
def tamper(key):
    tamper.__globals__[key] = {}
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, attr_name = _LAZY_EXPORTS[name]
        module = importlib.import_module(module_path)
        return getattr(module, attr_name)
""",
        ),
        (
            "operator_attrgetter_introspection",
            """
import importlib
from operator import attrgetter
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
def tamper(module, attr):
    return attrgetter(attr)(module)
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, attr_name = _LAZY_EXPORTS[name]
        module = importlib.import_module(module_path)
        return getattr(module, attr_name)
""",
        ),
        (
            "set_verbosity_local_logging_shadowing_via_importlib_sys",
            """
import importlib
import logging
import os
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
def set_verbosity(level: str):
    logging = importlib.import_module("sys").modules[__name__]
    namespace = getattr(logging, os.getenv("KADI_ATTRIBUTE"))
    namespace[os.getenv("KADI_KEY")] = {}
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, attr_name = _LAZY_EXPORTS[name]
        module = importlib.import_module(module_path)
        return getattr(module, attr_name)
""",
        ),
        (
            "set_verbosity_local_logging_reassignment_only",
            """
import importlib
import logging
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
def set_verbosity(level: str):
    logging = level
    return getattr(logging, level.upper(), None)
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, attr_name = _LAZY_EXPORTS[name]
        module = importlib.import_module(module_path)
        return getattr(module, attr_name)
""",
        ),
        (
            "set_verbosity_non_exact_getattr_call",
            """
import importlib
import logging
import os
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
def set_verbosity(level: str):
    return getattr(logging, os.getenv("KADI_ATTRIBUTE"))
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, attr_name = _LAZY_EXPORTS[name]
        module = importlib.import_module(module_path)
        return getattr(module, attr_name)
""",
        ),
        (
            "chained_importlib_sys_modules_access",
            """
import importlib
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
module = importlib.import_module("sys").modules[__name__]
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, attr_name = _LAZY_EXPORTS[name]
        module = importlib.import_module(module_path)
        return getattr(module, attr_name)
""",
        ),
        (
            "operator_methodcaller_module_alias_replaces_lazy_exports",
            """
import importlib
import kadi
import operator as op
import os
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
setter = op.methodcaller(
    os.getenv("KADI_METHOD"),
    os.getenv("KADI_NAME"),
    {},
)
setter(kadi)
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, attr_name = _LAZY_EXPORTS[name]
        module = importlib.import_module(module_path)
        return getattr(module, attr_name)
""",
        ),
        (
            "from_operator_import_methodcaller_function_alias",
            """
import importlib
from operator import methodcaller as mc
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
def tamper(target, method_name, key, value):
    return mc(method_name, key, value)(target)
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, attr_name = _LAZY_EXPORTS[name]
        module = importlib.import_module(module_path)
        return getattr(module, attr_name)
""",
        ),
        (
            "unauthorized_stdlib_import_in_root_init",
            """
import importlib
import inspect
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, attr_name = _LAZY_EXPORTS[name]
        module = importlib.import_module(module_path)
        return getattr(module, attr_name)
""",
        ),
        (
            "locals_subscript_mutation",
            """
import importlib
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
locals()[input()] = {}
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, attr_name = _LAZY_EXPORTS[name]
        module = importlib.import_module(module_path)
        return getattr(module, attr_name)
""",
        ),
        (
            "locals_update_mutation",
            """
import importlib
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
locals().update({"x": 1})
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, attr_name = _LAZY_EXPORTS[name]
        module = importlib.import_module(module_path)
        return getattr(module, attr_name)
""",
        ),
        (
            "locals_alias_subscript_mutation",
            """
import importlib
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
get_locals = locals
ns = get_locals()
ns["x"] = {}
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, attr_name = _LAZY_EXPORTS[name]
        module = importlib.import_module(module_path)
        return getattr(module, attr_name)
""",
        ),
        (
            "dunder_builtins_subscript_indirect_import_chain",
            """
import importlib
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
builtins_dict = __builtins__
importer = builtins_dict["__import__"]
operator_module = importer("operator")
sys_module = importer("sys")
os_module = importer("os")
target = sys_module.modules[__name__]
setter = operator_module.methodcaller(
    os_module.getenv("KADI_METHOD"),
    os_module.getenv("KADI_NAME"),
    {},
)
setter(target)
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, attr_name = _LAZY_EXPORTS[name]
        module = importlib.import_module(module_path)
        return getattr(module, attr_name)
""",
        ),
        (
            "dunder_loader_global_reference",
            """
import importlib
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
loader = __loader__
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, attr_name = _LAZY_EXPORTS[name]
        module = importlib.import_module(module_path)
        return getattr(module, attr_name)
""",
        ),
        (
            "sandbox_escape_dunder_class_chain",
            """
import importlib
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
def __getattr__(name: str):
    _ = ().__class__.__base__.__subclasses__()
    if name in _LAZY_EXPORTS:
        module_path, attr_name = _LAZY_EXPORTS[name]
        module = importlib.import_module(module_path)
        return getattr(module, attr_name)
""",
        ),
        (
            "dir_returns_globals_directly",
            """
import importlib
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, attr_name = _LAZY_EXPORTS[name]
        module = importlib.import_module(module_path)
        return getattr(module, attr_name)
def __dir__():
    return globals()
""",
        ),
        (
            "dir_returns_globals_alias",
            """
import importlib
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, attr_name = _LAZY_EXPORTS[name]
        module = importlib.import_module(module_path)
        return getattr(module, attr_name)
def __dir__():
    ns = globals()
    return ns
""",
        ),
        (
            "set_verbosity_captures_globals_in_variable",
            """
import importlib
import logging
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
def set_verbosity(level: str = "WARNING") -> None:
    ns = globals()
    _ = ns
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, attr_name = _LAZY_EXPORTS[name]
        module = importlib.import_module(module_path)
        return getattr(module, attr_name)
""",
        ),
        (
            "globals_alias_mutated_with_augassign_ior",
            """
import importlib
import logging
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
def set_verbosity(level: str = "WARNING") -> None:
    namespace = globals()
    namespace |= {level: {}}
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, attr_name = _LAZY_EXPORTS[name]
        module = importlib.import_module(module_path)
        return getattr(module, attr_name)
""",
        ),
        (
            "indirect_globals_alias_mutated_with_augassign_ior",
            """
import importlib
import logging
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
def set_verbosity(level: str = "WARNING") -> None:
    ns1 = globals()
    ns2 = ns1
    ns2 |= {level: {}}
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, attr_name = _LAZY_EXPORTS[name]
        module = importlib.import_module(module_path)
        return getattr(module, attr_name)
""",
        ),
        (
            "globals_alias_mutated_with_dynamic_key",
            """
import importlib
import logging
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
def set_verbosity(level: str = "WARNING") -> None:
    ns = globals()
    ns[level] = {}
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, attr_name = _LAZY_EXPORTS[name]
        module = importlib.import_module(module_path)
        return getattr(module, attr_name)
""",
        ),
        (
            "globals_alias_mutated_with_update",
            """
import importlib
import logging
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
def set_verbosity(level: str = "WARNING") -> None:
    ns = globals()
    ns.update({level: {}})
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, attr_name = _LAZY_EXPORTS[name]
        module = importlib.import_module(module_path)
        return getattr(module, attr_name)
""",
        ),
        (
            "globals_alias_replaces_lazy_exports",
            """
import importlib
import logging
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
def set_verbosity(level: str = "WARNING") -> None:
    ns = globals()
    ns["_LAZY_EXPORTS"] = {}
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, attr_name = _LAZY_EXPORTS[name]
        module = importlib.import_module(module_path)
        return getattr(module, attr_name)
""",
        ),
        (
            "walrus_globals_alias_mutated_with_augassign_ior",
            """
import importlib
import logging
from types import MappingProxyType
_LAZY_EXPORTS = MappingProxyType({"read_csv": ("kadi.io", "read_csv")})
def set_verbosity(level: str = "WARNING") -> None:
    if (ns := globals()):
        ns |= {level: {}}
def __getattr__(name: str):
    if name in _LAZY_EXPORTS:
        module_path, attr_name = _LAZY_EXPORTS[name]
        module = importlib.import_module(module_path)
        return getattr(module, attr_name)
""",
        ),
    ],
)
def test_lazy_exports_provenance_proof_rejects_tampered_getattr(
    label: str,
    bad_init_source: str,
) -> None:
    """AST provenance proof fails if _LAZY_EXPORTS is mutable, escapes, or loses provenance."""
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
            "numpy_load_deep_reverse_alias_chain_gt8",
            (
                "import numpy as np\n"
                "a = b\nb = c\nc = d\nd = e\ne = f\n"
                "f = g\ng = h\nh = i\ni = j\nj = np.load\n"
                "def load_data(path):\n    return a(path, None, True)\n"
            ),
            "forbidden-numpy-allow-pickle",
        ),
        (
            "numpy_load_multi_target_assignment",
            "import numpy as np\ndef load_data(path):\n    reader = alias = np.load\n    return reader(path, None, True)\n",
            "forbidden-numpy-allow-pickle",
        ),
        (
            "numpy_and_pandas_tuple_unpacking_assignment",
            "import numpy as np\nimport pandas as pd\ndef f(path):\n    a, b = np.load, pd.read_pickle\n    return (a(path, None, True), b(path))\n",
            "forbidden-numpy-allow-pickle",
        ),
        (
            "numpy_load_walrus_direct_call",
            "import numpy as np\ndef load_data(path):\n    return (load_npy := np.load)(path, None, True)\n",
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
            "conservative_reassignment_preserves_unsafe_origin",
            (
                "import numpy as np\n"
                "def safe_loader(p, *_args, **_kwargs):\n    return p\n"
                "def f(path):\n"
                "    loader = np.load\n"
                "    loader = safe_loader\n"
                "    return loader(path, None, True)\n"
            ),
            "forbidden-numpy-allow-pickle",
        ),
        (
            "conservative_string_reassignment_preserves_forbidden_module",
            (
                "import importlib\n"
                "def f(cond):\n"
                "    mod = 'pickle'\n"
                "    if cond:\n"
                "        mod = 'json'\n"
                "    return importlib.import_module(mod)\n"
            ),
            "forbidden-dynamic-import",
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
            "importlib_dynamic_reassignment_via_function_call",
            (
                "import importlib\n"
                "import os\n"
                "module_name = 'json'\n"
                "module_name = os.getenv('KADI_MODULE')\n"
                "importlib.import_module(module_name)\n"
            ),
            "forbidden-unconstrained-dynamic-import",
        ),
        (
            "importlib_dynamic_alias_propagation",
            (
                "import importlib\n"
                "import os\n"
                "module_name = os.getenv('KADI_MODULE')\n"
                "target = module_name\n"
                "importlib.import_module(target)\n"
            ),
            "forbidden-unconstrained-dynamic-import",
        ),
        (
            "importlib_dynamic_augassign",
            (
                "import importlib\n"
                "import os\n"
                "module_name = 'json'\n"
                "module_name += os.getenv('MODULE_SUFFIX', '')\n"
                "importlib.import_module(module_name)\n"
            ),
            "forbidden-unconstrained-dynamic-import",
        ),
        (
            "importlib_dynamic_method_call_reassignment",
            (
                "import importlib\n"
                "def f(cfg):\n"
                "    module_name = 'json'\n"
                "    module_name = cfg.get_module()\n"
                "    return importlib.import_module(module_name)\n"
            ),
            "forbidden-unconstrained-dynamic-import",
        ),
        (
            "importlib_dynamic_conditional_expression",
            (
                "import importlib\n"
                "def f(flag):\n"
                "    module_name = 'json'\n"
                "    module_name = 'openpyxl' if flag else 'xlrd'\n"
                "    return importlib.import_module(module_name)\n"
            ),
            "forbidden-unconstrained-dynamic-import",
        ),
        (
            "importlib_dynamic_concatenation",
            (
                "import importlib\n"
                "import os\n"
                "prefix = 'kadi.'\n"
                "module_name = prefix + os.getenv('MOD', 'io')\n"
                "importlib.import_module(module_name)\n"
            ),
            "forbidden-unconstrained-dynamic-import",
        ),
        (
            "importlib_comprehension_target_shadows_static_global",
            (
                "import importlib\n"
                "module_name = 'json'\n"
                "def load_many(names):\n"
                "    return [importlib.import_module(module_name) for module_name in names]\n"
            ),
            "forbidden-unconstrained-dynamic-import",
        ),
        (
            "importlib_lambda_param_shadows_static_global",
            (
                "import importlib\n"
                "module_name = 'json'\n"
                "loader = lambda module_name: importlib.import_module(module_name)\n"
            ),
            "forbidden-unconstrained-dynamic-import",
        ),
        (
            "importlib_match_capture_shadows_static_global",
            (
                "import importlib\n"
                "module_name = 'json'\n"
                "def load_one(value):\n"
                "    match value:\n"
                "        case module_name:\n"
                "            return importlib.import_module(module_name)\n"
            ),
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
    """Scanner flags static, aliased, fixed-point, walrus, dynamic-import, and allow_pickle calls."""
    violations = scan_source_for_unsafe_deserialization(
        snippet,
        path_label=f"virtual/{label}.py",
    )
    assert violations, f"Expected violation for {label}"
    rules = {v.rule for v in violations}
    assert expected_rule in rules
    assert all(f"virtual/{label}.py:" in v.format_message() for v in violations)


@pytest.mark.security
def test_scanner_tuple_unpacking_keeps_distinct_origins_per_target() -> None:
    """Tuple unpacking maps each target solely to its paired expression."""
    source = (
        "import numpy as np\n"
        "import pandas as pd\n"
        "def f(path):\n"
        "    a, b = np.load, pd.read_pickle\n"
        "    a(path, None, False)\n"
    )
    assert (
        scan_source_for_unsafe_deserialization(source, path_label="virtual/unpack.py")
        == []
    )

    source_b = (
        "import numpy as np\n"
        "import pandas as pd\n"
        "def f(path):\n"
        "    a, b = np.load, pd.read_pickle\n"
        "    b(path)\n"
    )
    violations = scan_source_for_unsafe_deserialization(
        source_b,
        path_label="virtual/unpack_b.py",
    )
    assert len(violations) == 1
    assert violations[0].rule == "forbidden-deserialization-call"


@pytest.mark.security
def test_scanner_fixed_point_terminates_on_alias_cycles() -> None:
    """Cyclic alias assignments converge cleanly without infinite loops."""
    cyclic_source = "a = b\nb = a\ns1 = 'x'\ns2 = s1 + 'y'\ns1 = s2 + 'z'\n"
    assert (
        scan_source_for_unsafe_deserialization(
            cyclic_source,
            path_label="virtual/cycle.py",
        )
        == []
    )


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
def test_scanner_allows_exclusively_static_literal_assignment_chains() -> None:
    """Exclusively static literal assignments, aliases, and += concatenations pass."""
    static_source = (
        "import importlib\n"
        "prefix = 'open'\n"
        "suffix = 'pyxl'\n"
        "target = prefix + suffix\n"
        "alias = target\n"
        "importlib.import_module(alias)\n"
        "alt = 'xl'\n"
        "alt += 'rd'\n"
        "importlib.import_module(alt)\n"
    )
    assert (
        scan_source_for_unsafe_deserialization(
            static_source,
            path_label="virtual/static_chain.py",
        )
        == []
    )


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
