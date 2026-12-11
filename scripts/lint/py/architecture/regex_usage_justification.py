"""AST-level justification rules for non-production regex usage warnings."""

import ast

JUSTIFIED_MARKER = "regex: justified -"
PLAYWRIGHT_LOCATOR_METHODS = frozenset(
    {"get_by_role", "get_by_text", "get_by_label", "get_by_placeholder", "get_by_test_id", "get_by_title", "locator"}
)


def module_aliases(tree: ast.Module) -> tuple[set[str], dict[str, str]]:
    modules: set[str] = set()
    members: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "re":
                    modules.add(alias.asname or "re")
        elif isinstance(node, ast.ImportFrom) and node.module == "re":
            for alias in node.names:
                members[alias.asname or alias.name] = alias.name
    return modules, members


def _is_expect_call(node: ast.Call) -> bool:
    return isinstance(node.func, ast.Name) and node.func.id == "expect"


def is_field_pattern(node: ast.Call) -> bool:
    return (
        isinstance(node.func, ast.Name)
        and node.func.id == "Field"
        and any(keyword.arg == "pattern" for keyword in node.keywords)
    )


def _re_api_function_name(node: ast.Call, modules: set[str], members: dict[str, str]) -> str | None:
    if isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name):
        return node.func.attr if node.func.value.id in modules else None
    if isinstance(node.func, ast.Name):
        return members.get(node.func.id)
    return None


def is_re_compile_call(node: ast.Call, modules: set[str], members: dict[str, str]) -> bool:
    return _re_api_function_name(node, modules, members) == "compile"


def is_playwright_url_match_call(node: ast.Call, modules: set[str], members: dict[str, str]) -> bool:
    """Matches `re.search(<pattern>, <expr>.url)` / `re.match(...)` used against Playwright response/route URLs."""
    if _re_api_function_name(node, modules, members) not in {"search", "match", "fullmatch"}:
        return False
    if len(node.args) < 2:
        return False
    subject = node.args[1]
    return isinstance(subject, ast.Attribute) and subject.attr == "url"


def _is_playwright_assertion_call(node: ast.Call) -> bool:
    if _is_expect_call(node):
        return True
    if isinstance(node.func, ast.Attribute):
        if node.func.attr in PLAYWRIGHT_LOCATOR_METHODS:
            return True
        if isinstance(node.func.value, ast.Call) and _is_expect_call(node.func.value):
            return True
    return False


def _module_level_re_compile_targets(tree: ast.Module, modules: set[str], members: dict[str, str]) -> set[str]:
    targets: set[str] = set()
    for node in tree.body:
        if not isinstance(node, ast.Assign) or not isinstance(node.value, ast.Call):
            continue
        if not is_re_compile_call(node.value, modules, members):
            continue
        for target in node.targets:
            if isinstance(target, ast.Name):
                targets.add(target.id)
    return targets


def _has_playwright_reference(tree: ast.Module, name: str) -> bool:
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or not _is_playwright_assertion_call(node):
            continue
        for arg in list(node.args) + [keyword.value for keyword in node.keywords]:
            if isinstance(arg, ast.Name) and arg.id == name:
                return True
    return False


def has_justification_comment(lines: list[str], lineno: int) -> bool:
    for candidate_line in (lineno, lineno - 1):
        if 1 <= candidate_line <= len(lines) and JUSTIFIED_MARKER in lines[candidate_line - 1]:
            return True
    return False


class PlaywrightRegexJustifier:
    """Decides whether a regex candidate is justified by Playwright assertion usage or an explicit marker comment."""

    def __init__(self, tree: ast.Module, lines: list[str], modules: set[str], members: dict[str, str]) -> None:
        self._tree = tree
        self._lines = lines
        self._modules = modules
        self._members = members
        self._parents: dict[ast.AST, ast.AST] = {}
        for parent in ast.walk(tree):
            for child in ast.iter_child_nodes(parent):
                self._parents[child] = parent
        self._module_level_compile_targets = {
            name
            for name in _module_level_re_compile_targets(tree, modules, members)
            if _has_playwright_reference(tree, name)
        }

    def _ancestors_of(self, node: ast.AST) -> list[ast.AST]:
        chain: list[ast.AST] = []
        current = node
        while current in self._parents:
            current = self._parents[current]
            chain.append(current)
        return chain

    def _has_playwright_ancestor(self, node: ast.AST) -> bool:
        return any(
            isinstance(ancestor, ast.Call) and _is_playwright_assertion_call(ancestor)
            for ancestor in self._ancestors_of(node)
        )

    def _enclosing_compile_call(self, node: ast.AST) -> ast.Call | None:
        for ancestor in self._ancestors_of(node):
            if isinstance(ancestor, ast.Call) and is_re_compile_call(ancestor, self._modules, self._members):
                return ancestor
        return None

    def _is_compile_call_justified(self, node: ast.Call) -> bool:
        if self._has_playwright_ancestor(node):
            return True
        if has_justification_comment(self._lines, node.lineno):
            return True
        parent = self._parents.get(node)
        if isinstance(parent, ast.Assign):
            return any(
                isinstance(target, ast.Name) and target.id in self._module_level_compile_targets
                for target in parent.targets
            )
        return False

    def is_justified(self, node: ast.Call) -> bool:
        if is_playwright_url_match_call(node, self._modules, self._members):
            return True
        if is_re_compile_call(node, self._modules, self._members):
            return self._is_compile_call_justified(node)
        enclosing = self._enclosing_compile_call(node)
        return enclosing is not None and self._is_compile_call_justified(enclosing)
