"""Static evidence checks for the closed E2E security-oracle inventory."""

from __future__ import annotations

import ast
from enum import StrEnum
from pathlib import Path
from typing import TypeGuard

from scripts.packages.test_quality.violation import Violation


class SecurityScenarioId(StrEnum):
    """The closed security-oracle scenarios owned by this task."""

    REGULAR_USER_ADMIN_DENIAL = "regular-user-admin-denial"
    UNAUTHENTICATED_CHAT_REDIRECT = "unauthenticated-chat-redirect"
    INVALID_CREDENTIALS_CHAT_DENIAL = "login-invalid-credentials-error-surface"


def inventory_violations(path: Path, scenarios: list[SecurityScenarioId | None]) -> list[Violation]:
    """Report missing or duplicate production security scenarios."""
    required = set(SecurityScenarioId)
    present = {scenario for scenario in scenarios if scenario is not None}
    violations = [
        Violation(path, 1, 1, f"security scenario inventory is missing required scenario: {scenario.value}")
        for scenario in sorted(required - present)
    ]
    violations.extend(
        Violation(path, 1, 1, f"security scenario inventory has duplicate scenario: {scenario.value}")
        for scenario in sorted(present)
        if scenarios.count(scenario) > 1
    )
    return violations


def evidence_violations(
    path: Path,
    function: ast.FunctionDef | ast.AsyncFunctionDef,
    *,
    scenario_id: str,
    stable_selectors: tuple[str, ...],
    forbidden_url_part: str | None,
    required_redirect_url_part: str | None,
) -> list[Violation]:
    """Report missing denial-helper, URL, selector, and redirect evidence."""
    candidate_selectors = _denial_helper_candidate_selectors(function)
    candidate_url_parts = _denial_helper_forbidden_url_parts(function)
    violations = [
        _violation(path, function, f"{scenario_id}: stable selector {selector} is missing from {function.name}")
        for selector in stable_selectors
        if selector not in candidate_selectors
    ]
    if not _calls_denial_helper(function):
        violations.append(
            _violation(
                path,
                function,
                f"{scenario_id}: {function.name} must call the fail-closed authorization helper expect_denied",
            )
        )
    elif forbidden_url_part not in candidate_url_parts:
        violations.append(
            _violation(
                path,
                function,
                f"{scenario_id}: forbidden URL part {forbidden_url_part!r} is missing from {function.name}",
            )
        )
    if required_redirect_url_part and not _has_redirect_url_assertion(function, required_redirect_url_part):
        violations.append(
            _violation(
                path,
                function,
                f"{scenario_id}: required redirect URL part {required_redirect_url_part!r} "
                f"is missing from {function.name}",
            )
        )
    return violations


def _violation(path: Path, function: ast.FunctionDef | ast.AsyncFunctionDef, message: str) -> Violation:
    return Violation(path, function.lineno, function.col_offset + 1, message)


def _denial_helper_candidate_selectors(function: ast.FunctionDef | ast.AsyncFunctionDef) -> set[str]:
    selectors: set[str] = set()
    for node in ast.walk(function):
        if not _is_denial_helper_call(node):
            continue
        for keyword in node.keywords:
            if keyword.arg == "forbidden_locators":
                selectors.update(_test_id_selectors(keyword.value))
    return selectors


def _denial_helper_forbidden_url_parts(function: ast.FunctionDef | ast.AsyncFunctionDef) -> set[str]:
    return {
        keyword.value.value
        for node in ast.walk(function)
        if _is_denial_helper_call(node)
        for keyword in node.keywords
        if keyword.arg == "forbidden_url_part"
        and isinstance(keyword.value, ast.Constant)
        and isinstance(keyword.value.value, str)
    }


def _has_redirect_url_assertion(function: ast.FunctionDef | ast.AsyncFunctionDef, expected_part: str) -> bool:
    return any(
        _is_page_url_assertion(node) and any(expected_part in literal for literal in _string_literals(node))
        for node in ast.walk(function)
        if isinstance(node, ast.Call)
    )


def _is_page_url_assertion(node: ast.Call) -> bool:
    if not isinstance(node.func, ast.Attribute) or node.func.attr != "to_have_url":
        return False
    return (
        isinstance(node.func.value, ast.Call)
        and isinstance(node.func.value.func, ast.Name)
        and node.func.value.func.id == "expect"
        and len(node.func.value.args) == 1
        and isinstance(node.func.value.args[0], ast.Name)
        and node.func.value.args[0].id == "page"
    )


def _string_literals(node: ast.AST) -> set[str]:
    return {value.value for value in ast.walk(node) if isinstance(value, ast.Constant) and isinstance(value.value, str)}


def _calls_denial_helper(function: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    return any(_is_denial_helper_call(node) for node in ast.walk(function))


def _is_denial_helper_call(node: ast.AST) -> TypeGuard[ast.Call]:
    return isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "expect_denied"


def _test_id_selectors(node: ast.AST) -> set[str]:
    return {
        call.args[0].value
        for call in ast.walk(node)
        if isinstance(call, ast.Call)
        and isinstance(call.func, ast.Attribute)
        and call.func.attr == "get_by_test_id"
        and call.args
        and isinstance(call.args[0], ast.Constant)
        and isinstance(call.args[0].value, str)
    }
