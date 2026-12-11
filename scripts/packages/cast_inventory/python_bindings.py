"""Lexical binding resolution for the closed ``typing.cast`` extractor."""

from __future__ import annotations

import ast
from collections import defaultdict
from collections.abc import Sequence


class BindingEvent:
    def __init__(self, line: int, value: str, *, certain: bool) -> None:
        self.line = line
        self.value = value
        self.certain = certain


class Scope:
    def __init__(self, parent: Scope | None, kind: str) -> None:
        self.parent = parent
        self.kind = kind
        self.events: dict[str, list[BindingEvent]] = defaultdict(list)

    def add(self, name: str, line: int, value: str, *, certain: bool = True) -> None:
        self.events[name].append(BindingEvent(line, value, certain=certain))

    def resolve(self, name: str, line: int) -> str | None:
        local = self.events.get(name, [])
        preceding = [event for event in local if event.line < line]
        if preceding:
            latest = max(preceding, key=lambda event: event.line)
            return latest.value if latest.certain else "unresolved"
        if local:
            return "unresolved"
        return self.parent.resolve(name, line) if self.parent else None

    def has_recognized_cast(self, name: str) -> bool:
        values = {event.value for event in self.events.get(name, [])}
        return bool(values & {"typing", "typing.cast", "unsupported"}) or (
            self.parent.has_recognized_cast(name) if self.parent else False
        )


def _target_names(target: ast.expr) -> list[str]:
    if isinstance(target, ast.Name):
        return [target.id]
    if isinstance(target, (ast.Tuple, ast.List)):
        return [name for item in target.elts for name in _target_names(item)]
    if isinstance(target, ast.Starred):
        return _target_names(target.value)
    return []


def _record_import(statement: ast.ImportFrom | ast.Import, scope: Scope, *, certain: bool) -> None:
    line = statement.lineno
    if isinstance(statement, ast.ImportFrom):
        for imported in statement.names:
            name = imported.asname or imported.name
            if statement.module == "typing" and imported.name == "cast":
                scope.add(name, line, "typing.cast", certain=certain)
            elif statement.module == "typing" and imported.name == "*":
                scope.add("cast", line, "unsupported", certain=certain)
            elif statement.module in {"typing_extensions", "typing_extensions_extensions"} and imported.name == "cast":
                scope.add(name, line, "unsupported", certain=certain)
        return
    for imported in statement.names:
        if imported.name == "typing":
            scope.add(imported.asname or "typing", line, "typing", certain=certain)


def _record_target(target: ast.expr, line: int, scope: Scope, *, certain: bool) -> None:
    for name in _target_names(target):
        scope.add(name, line, "shadowed", certain=certain)


def _record_match_pattern(pattern: ast.pattern, line: int, scope: Scope, *, certain: bool) -> None:
    for node in ast.walk(pattern):
        if isinstance(node, ast.MatchAs) and node.name:
            scope.add(node.name, line, "shadowed", certain=certain)
        if isinstance(node, ast.MatchStar) and node.name:
            scope.add(node.name, line, "shadowed", certain=certain)


def _branch_certainty(test: ast.expr, inherited: bool) -> tuple[bool, bool]:
    if isinstance(test, ast.Constant) and isinstance(test.value, bool):
        return inherited and test.value, inherited and not test.value
    return False, False


def _record_simple_binding(statement: ast.stmt, scope: Scope, *, certain: bool) -> bool:
    line = getattr(statement, "lineno", 0)
    if isinstance(statement, (ast.ImportFrom, ast.Import)):
        _record_import(statement, scope, certain=certain)
    elif isinstance(statement, ast.Assign):
        for target in statement.targets:
            _record_target(target, line, scope, certain=certain)
    elif isinstance(statement, (ast.AnnAssign, ast.AugAssign)):
        _record_target(statement.target, line, scope, certain=certain)
    elif isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        scope.add(statement.name, line, "shadowed", certain=certain)
    else:
        return False
    return True


def _record_control_flow(statement: ast.stmt, scope: Scope, *, certain: bool) -> bool:
    line = getattr(statement, "lineno", 0)
    if isinstance(statement, (ast.For, ast.AsyncFor)):
        _record_target(statement.target, line, scope, certain=False)
        _record_body(statement.body, scope, certain=False)
        _record_body(statement.orelse, scope, certain=False)
    elif isinstance(statement, ast.If):
        body_certain, else_certain = _branch_certainty(statement.test, certain)
        _record_body(statement.body, scope, certain=body_certain)
        _record_body(statement.orelse, scope, certain=else_certain)
    elif isinstance(statement, ast.While):
        _record_body(statement.body, scope, certain=False)
        _record_body(statement.orelse, scope, certain=False)
    elif isinstance(statement, (ast.With, ast.AsyncWith)):
        for item in statement.items:
            if item.optional_vars:
                _record_target(item.optional_vars, line, scope, certain=False)
        _record_body(statement.body, scope, certain=False)
    elif isinstance(statement, ast.Try):
        _record_body(statement.body, scope, certain=False)
        _record_body(statement.orelse, scope, certain=False)
        _record_body(statement.finalbody, scope, certain=False)
        for handler in statement.handlers:
            if handler.name:
                scope.add(handler.name, handler.lineno, "shadowed", certain=False)
            _record_body(handler.body, scope, certain=False)
    elif isinstance(statement, ast.Match):
        for case in statement.cases:
            _record_match_pattern(case.pattern, line, scope, certain=False)
            _record_body(case.body, scope, certain=False)
    else:
        return False
    return True


def _record_body(statements: list[ast.stmt], scope: Scope, *, certain: bool) -> None:
    for statement in statements:
        if _record_simple_binding(statement, scope, certain=certain):
            continue
        if _record_control_flow(statement, scope, certain=certain):
            continue
        for node in ast.walk(statement):
            if isinstance(node, ast.NamedExpr):
                _record_target(node.target, node.lineno, scope, certain=certain)


def _function_parameters(node: ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda) -> list[str]:
    arguments = [*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs]
    result = [argument.arg for argument in arguments]
    if node.args.vararg:
        result.append(node.args.vararg.arg)
    if node.args.kwarg:
        result.append(node.args.kwarg.arg)
    return result


def _function_parent(scope: Scope) -> Scope | None:
    return scope.parent if scope.kind == "class" else scope


def _attach_body_children(
    node: ast.AST,
    parent_scope: Scope,
    body_scope: Scope,
    body: Sequence[ast.AST],
    scopes: dict[ast.AST, Scope],
) -> None:
    for child_node in ast.iter_child_nodes(node):
        child_scope = body_scope if child_node in body else parent_scope
        _attach_node(child_node, child_scope, scopes)


def _attach_function(
    node: ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda,
    scope: Scope,
    scopes: dict[ast.AST, Scope],
) -> None:
    child = Scope(parent=_function_parent(scope), kind="function")
    scopes[node] = child
    for parameter in _function_parameters(node):
        child.add(parameter, 0, "shadowed")
    if isinstance(node, ast.Lambda):
        body: list[ast.stmt] = []
    else:
        body = node.body
    _record_body(body, child, certain=True)
    _attach_body_children(node, scope, child, body, scopes)


def _attach_class(node: ast.ClassDef, scope: Scope, scopes: dict[ast.AST, Scope]) -> None:
    child = Scope(parent=scope, kind="class")
    scopes[node] = child
    _record_body(node.body, child, certain=True)
    _attach_body_children(node, scope, child, node.body, scopes)


def _attach_comprehension(
    node: ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp,
    scope: Scope,
    scopes: dict[ast.AST, Scope],
) -> None:
    child = Scope(parent=scope, kind="comprehension")
    scopes[node] = child
    for generator in node.generators:
        _record_target(generator.target, generator.target.lineno, child, certain=True)
    for child_node in ast.iter_child_nodes(node):
        _attach_node(child_node, child, scopes)


def _attach_node(node: ast.AST, scope: Scope, scopes: dict[ast.AST, Scope]) -> None:
    scopes[node] = scope
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
        _attach_function(node, scope, scopes)
        return
    if isinstance(node, ast.ClassDef):
        _attach_class(node, scope, scopes)
        return
    if isinstance(node, (ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
        _attach_comprehension(node, scope, scopes)
        return
    for child_node in ast.iter_child_nodes(node):
        _attach_node(child_node, scope, scopes)


def build_scopes(tree: ast.Module) -> dict[ast.AST, Scope]:
    """Map AST nodes to their Python lexical lookup scope without leaking child bindings."""
    scopes: dict[ast.AST, Scope] = {}

    module_scope = Scope(parent=None, kind="module")
    scopes[tree] = module_scope
    _record_body(tree.body, module_scope, certain=True)
    for statement in tree.body:
        _attach_node(statement, module_scope, scopes)
    return scopes


def binding_for(call: ast.Call, scopes: dict[ast.AST, Scope]) -> str | None:
    scope = scopes[call]
    if isinstance(call.func, ast.Name):
        binding = scope.resolve(call.func.id, call.lineno)
        if binding == "typing.cast":
            return "direct"
        if scope.has_recognized_cast(call.func.id) and binding in {"unsupported", "shadowed", "unresolved"}:
            return "unresolved"
        return None
    if isinstance(call.func, ast.Attribute) and isinstance(call.func.value, ast.Name) and call.func.attr == "cast":
        name = call.func.value.id
        binding = scope.resolve(name, call.lineno)
        if binding == "typing":
            return "qualified"
        if scope.has_recognized_cast(name) and binding in {"unsupported", "shadowed", "unresolved"}:
            return "unresolved"
    return None
