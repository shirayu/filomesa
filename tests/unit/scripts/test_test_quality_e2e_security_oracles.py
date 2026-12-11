"""Regression tests for the closed E2E security-oracle inventory."""

from __future__ import annotations

import json
from pathlib import Path

from scripts.packages.test_quality.e2e_existence_scenarios import DEFAULT_MANIFEST_PATH, run_check

_REDIRECT_SOURCE = """
import re

from playwright.sync_api import expect
from tests.e2e.locators import expect_denied

def test_denial(page) -> None:
    expect(page).to_have_url(re.compile(r"/login(?:[/?#]|$)"))
    expect_denied(
        page,
        forbidden_url_part="chat",
        forbidden_locators=[page.get_by_test_id("logout-button")],
    )
"""

_ADMIN_SOURCE = """
from tests.e2e.locators import expect_denied

def test_denial(page) -> None:
    expect_denied(
        page,
        forbidden_url_part="admin",
        forbidden_locators=[page.get_by_test_id("users-table")],
    )
"""


def test_reports_a_resolved_security_row_missing_the_forbidden_url_part(tmp_path: Path) -> None:
    _write_e2e_file(
        tmp_path,
        "auth/test_denial.py",
        _REDIRECT_SOURCE.replace('forbidden_url_part="chat"', 'forbidden_url_part="admin"'),
    )

    violations = run_check(tmp_path, _write_manifest(tmp_path, [_chat_row()]))

    assert any("forbidden URL part 'chat' is missing" in violation.message for violation in violations)


def test_reports_a_resolved_security_row_missing_the_redirect_assertion(tmp_path: Path) -> None:
    _write_e2e_file(
        tmp_path,
        "auth/test_denial.py",
        _REDIRECT_SOURCE.replace('expect(page).to_have_url(re.compile(r"/login(?:[/?#]|$)"))\n    ', ""),
    )

    violations = run_check(tmp_path, _write_manifest(tmp_path, [_chat_row()]))

    assert any("required redirect URL part 'login' is missing" in violation.message for violation in violations)


def test_default_inventory_requires_every_security_scenario(tmp_path: Path) -> None:
    _write_e2e_file(tmp_path, "admin/test_denial.py", _ADMIN_SOURCE)
    _write_manifest(
        tmp_path,
        [
            {
                "scenario_id": "regular-user-admin-denial",
                "description": "fixture regular-user admin denial",
                "path": "tests/e2e/admin/test_denial.py",
                "test_function": "test_denial",
                "disposition": "security_resolved",
                "stable_selectors": ["users-table"],
                "security_scenario": "regular-user-admin-denial",
                "forbidden_url_part": "admin",
                "reason": "fixture security oracle",
            }
        ],
    )

    violations = run_check(tmp_path, DEFAULT_MANIFEST_PATH)

    assert {
        "security scenario inventory is missing required scenario: unauthenticated-chat-redirect",
        "security scenario inventory is missing required scenario: login-invalid-credentials-error-surface",
    }.issubset({violation.message for violation in violations})


def _chat_row() -> dict[str, object]:
    return {
        "scenario_id": "unauthenticated-chat-redirect",
        "description": "fixture unauthenticated chat redirect",
        "path": "tests/e2e/auth/test_denial.py",
        "test_function": "test_denial",
        "disposition": "security_resolved",
        "stable_selectors": ["logout-button"],
        "security_scenario": "unauthenticated-chat-redirect",
        "forbidden_url_part": "chat",
        "required_redirect_url_part": "login",
        "reason": "fixture security oracle",
    }


def _write_manifest(root: Path, scenarios: list[dict[str, object]]) -> Path:
    manifest = root / DEFAULT_MANIFEST_PATH
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text(json.dumps({"version": 1, "scenarios": scenarios}), encoding="utf-8")
    return manifest


def _write_e2e_file(root: Path, relative_name: str, source: str) -> None:
    path = root / "tests/e2e" / relative_name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(source.lstrip(), encoding="utf-8")
