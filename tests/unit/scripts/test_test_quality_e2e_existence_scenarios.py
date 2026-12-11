"""Independent fixtures for the closed E2E existence scenario inventory check."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from scripts.packages.test_quality.e2e_existence_scenarios import DEFAULT_MANIFEST_PATH, run_check

_MIGRATED_SOURCE = """
from tests.e2e.locators import expect_any_attached

def test_create_button_visible(page) -> None:
    expect_any_attached(page, [page.get_by_test_id("create-button")], what="create button")
"""

_DELETED_SOURCE = """
def test_other_scenario(page) -> None:
    assert page.url
"""

_HANDOFF_SOURCE = """
def test_denial(page) -> None:
    for indicator in [page.get_by_text("forbidden")]:  # lint: allow-soft-locator - authorization oracle handoff
        if indicator.count() > 0:
            return
"""

_RESOLVED_SECURITY_SOURCE = """
from tests.e2e.locators import expect_denied

def test_denial(page) -> None:
    expect_denied(
        page,
        forbidden_url_part="admin",
        forbidden_locators=[page.get_by_test_id("users-table")],
    )
"""


def test_accepts_a_closed_inventory(tmp_path: Path) -> None:
    _write_e2e_file(tmp_path, "admin/test_page.py", _MIGRATED_SOURCE)
    _write_e2e_file(tmp_path, "admin/test_deleted.py", _DELETED_SOURCE)
    _write_e2e_file(tmp_path, "auth/test_handoff.py", _HANDOFF_SOURCE)
    _write_e2e_file(tmp_path, "admin/test_denial.py", _RESOLVED_SECURITY_SOURCE)
    manifest = _write_manifest(
        tmp_path,
        [
            _row(
                scenario_id="create-button-visible",
                path="tests/e2e/admin/test_page.py",
                test_function="test_create_button_visible",
                disposition="migrated",
                stable_selectors=["create-button"],
            ),
            _row(
                scenario_id="removed-feature",
                path="tests/e2e/admin/test_deleted.py",
                test_function="test_removed_feature",
                disposition="deleted",
            ),
            _row(
                scenario_id="denial-oracle",
                path="tests/e2e/auth/test_handoff.py",
                test_function="test_denial",
                disposition="security_handoff",
                handoff_owner="e2e-authorization-negative-oracles",
            ),
            _row(
                scenario_id="resolved-denial-oracle",
                path="tests/e2e/admin/test_denial.py",
                test_function="test_denial",
                disposition="security_resolved",
                stable_selectors=["users-table"],
                security_scenario="regular-user-admin-denial",
                forbidden_url_part="admin",
            ),
        ],
    )

    assert run_check(tmp_path, manifest) == []


def test_fails_closed_when_the_manifest_is_missing(tmp_path: Path) -> None:
    violations = run_check(tmp_path, DEFAULT_MANIFEST_PATH)

    assert len(violations) == 1
    assert violations[0].path == DEFAULT_MANIFEST_PATH
    assert "manifest is missing" in violations[0].message


def test_reports_a_manifest_version_violation(tmp_path: Path) -> None:
    _write_e2e_file(tmp_path, "test_page.py", _MIGRATED_SOURCE)
    manifest = tmp_path / "config/lint/e2e-existence-scenarios.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_text(json.dumps({"version": 2, "scenarios": []}), encoding="utf-8")

    violations = run_check(tmp_path, manifest)

    assert violations
    assert any("schema violation" in violation.message for violation in violations)


def test_reports_duplicate_scenario_ids(tmp_path: Path) -> None:
    _write_e2e_file(tmp_path, "admin/test_page.py", _MIGRATED_SOURCE)
    manifest = _write_manifest(
        tmp_path,
        [
            _row(
                scenario_id="same-id",
                path="tests/e2e/admin/test_page.py",
                test_function="test_create_button_visible",
                disposition="migrated",
                stable_selectors=["create-button"],
            ),
            _row(
                scenario_id="same-id",
                path="tests/e2e/admin/test_page.py",
                test_function="test_create_button_visible",
                disposition="migrated",
                stable_selectors=["create-button"],
            ),
        ],
    )

    violations = run_check(tmp_path, manifest)

    assert any("duplicate e2e existence scenario id" in violation.message for violation in violations)


def test_reports_a_migrated_row_missing_the_helper_call(tmp_path: Path) -> None:
    _write_e2e_file(
        tmp_path,
        "admin/test_page.py",
        """
def test_create_button_visible(page) -> None:
    assert page.get_by_test_id("create-button")
""",
    )
    manifest = _write_manifest(
        tmp_path,
        [
            _row(
                scenario_id="create-button-visible",
                path="tests/e2e/admin/test_page.py",
                test_function="test_create_button_visible",
                disposition="migrated",
                stable_selectors=["create-button"],
            )
        ],
    )

    violations = run_check(tmp_path, manifest)

    assert any("fail-closed existence helper" in violation.message for violation in violations)


def test_missing_candidate_is_a_failure(tmp_path: Path) -> None:
    _write_e2e_file(
        tmp_path,
        "admin/test_page.py",
        _MIGRATED_SOURCE.replace("create-button", "renamed-create-button"),
    )
    manifest = _write_manifest(
        tmp_path,
        [
            _row(
                scenario_id="create-button-visible",
                path="tests/e2e/admin/test_page.py",
                test_function="test_create_button_visible",
                disposition="migrated",
                stable_selectors=["create-button"],
            )
        ],
    )

    violations = run_check(tmp_path, manifest)

    assert any("stable selector create-button is missing" in violation.message for violation in violations)


def test_reports_a_migrated_row_missing_a_stable_selector(tmp_path: Path) -> None:
    _write_e2e_file(
        tmp_path,
        "admin/test_page.py",
        """
from tests.e2e.locators import expect_any_attached

def test_create_button_visible(page) -> None:
    expect_any_attached(page, [page.get_by_test_id("other-control")], what="create button")
""",
    )
    manifest = _write_manifest(
        tmp_path,
        [
            _row(
                scenario_id="create-button-visible",
                path="tests/e2e/admin/test_page.py",
                test_function="test_create_button_visible",
                disposition="migrated",
                stable_selectors=["create-button"],
            )
        ],
    )

    violations = run_check(tmp_path, manifest)

    assert any("stable selector create-button is missing" in violation.message for violation in violations)


def test_reports_a_migrated_row_when_the_selector_only_appears_outside_helper_candidates(tmp_path: Path) -> None:
    _write_e2e_file(
        tmp_path,
        "admin/test_page.py",
        """
from tests.e2e.locators import expect_any_attached

def test_create_button_visible(page) -> None:
    expect_any_attached(page, [page.get_by_test_id("other-control")], what="create-button")
""",
    )
    manifest = _write_manifest(
        tmp_path,
        [
            _row(
                scenario_id="create-button-visible",
                path="tests/e2e/admin/test_page.py",
                test_function="test_create_button_visible",
                disposition="migrated",
                stable_selectors=["create-button"],
            )
        ],
    )

    violations = run_check(tmp_path, manifest)

    assert any("stable selector create-button is missing" in violation.message for violation in violations)


def test_reports_a_migrated_row_without_any_stable_selector(tmp_path: Path) -> None:
    _write_e2e_file(tmp_path, "admin/test_page.py", _MIGRATED_SOURCE)
    manifest = _write_manifest(
        tmp_path,
        [
            _row(
                scenario_id="create-button-visible",
                path="tests/e2e/admin/test_page.py",
                test_function="test_create_button_visible",
                disposition="migrated",
            )
        ],
    )

    violations = run_check(tmp_path, manifest)

    assert any("must pin at least one stable selector" in violation.message for violation in violations)


def test_reports_a_deleted_row_whose_function_still_exists(tmp_path: Path) -> None:
    _write_e2e_file(
        tmp_path,
        "admin/test_page.py",
        """
def test_removed_feature(page) -> None:
    assert page.url
""",
    )
    manifest = _write_manifest(
        tmp_path,
        [
            _row(
                scenario_id="removed-feature",
                path="tests/e2e/admin/test_page.py",
                test_function="test_removed_feature",
                disposition="deleted",
            )
        ],
    )

    violations = run_check(tmp_path, manifest)

    assert any("deleted scenario still defines" in violation.message for violation in violations)


def test_reports_a_handoff_row_without_an_exemption(tmp_path: Path) -> None:
    _write_e2e_file(
        tmp_path,
        "auth/test_handoff.py",
        """
def test_denial(page) -> None:
    for indicator in [page.get_by_text("forbidden")]:
        if indicator.count() > 0:
            return
""",
    )
    manifest = _write_manifest(
        tmp_path,
        [
            _row(
                scenario_id="denial-oracle",
                path="tests/e2e/auth/test_handoff.py",
                test_function="test_denial",
                disposition="security_handoff",
                handoff_owner="e2e-authorization-negative-oracles",
            )
        ],
    )

    violations = run_check(tmp_path, manifest)

    assert any("security handoff must carry" in violation.message for violation in violations)
    assert any(
        "not registered in the closed existence scenario inventory" in violation.message for violation in violations
    )


def test_reports_a_handoff_row_without_an_owner(tmp_path: Path) -> None:
    _write_e2e_file(tmp_path, "auth/test_handoff.py", _HANDOFF_SOURCE)
    manifest = _write_manifest(
        tmp_path,
        [
            _row(
                scenario_id="denial-oracle",
                path="tests/e2e/auth/test_handoff.py",
                test_function="test_denial",
                disposition="security_handoff",
            )
        ],
    )

    violations = run_check(tmp_path, manifest)

    assert any("security handoff requires a handoff owner" in violation.message for violation in violations)


def test_reports_a_resolved_security_row_missing_the_denial_helper(tmp_path: Path) -> None:
    _write_e2e_file(
        tmp_path,
        "admin/test_denial.py",
        """
def test_denial(page) -> None:
    assert "admin" not in page.url
""",
    )
    manifest = _write_manifest(
        tmp_path,
        [
            _row(
                scenario_id="resolved-denial-oracle",
                path="tests/e2e/admin/test_denial.py",
                test_function="test_denial",
                disposition="security_resolved",
                stable_selectors=["users-table"],
                security_scenario="regular-user-admin-denial",
                forbidden_url_part="admin",
            )
        ],
    )

    violations = run_check(tmp_path, manifest)

    assert any("must call the fail-closed authorization helper" in violation.message for violation in violations)


def test_reports_a_resolved_security_row_missing_the_privileged_selector(tmp_path: Path) -> None:
    _write_e2e_file(
        tmp_path,
        "admin/test_denial.py",
        _RESOLVED_SECURITY_SOURCE.replace("users-table", "other-table"),
    )
    manifest = _write_manifest(
        tmp_path,
        [
            _row(
                scenario_id="resolved-denial-oracle",
                path="tests/e2e/admin/test_denial.py",
                test_function="test_denial",
                disposition="security_resolved",
                stable_selectors=["users-table"],
                security_scenario="regular-user-admin-denial",
                forbidden_url_part="admin",
            )
        ],
    )

    violations = run_check(tmp_path, manifest)

    assert any("stable selector users-table is missing" in violation.message for violation in violations)


def test_reports_an_unregistered_live_fall_through(tmp_path: Path) -> None:
    _write_e2e_file(tmp_path, "admin/test_page.py", _MIGRATED_SOURCE)
    _write_e2e_file(
        tmp_path,
        "user/test_unregistered.py",
        """
def test_unregistered_search(page) -> None:
    for locator in [page.get_by_text("search")]:
        if locator.count() > 0:
            return
""",
    )
    manifest = _write_manifest(
        tmp_path,
        [
            _row(
                scenario_id="create-button-visible",
                path="tests/e2e/admin/test_page.py",
                test_function="test_create_button_visible",
                disposition="migrated",
                stable_selectors=["create-button"],
            )
        ],
    )

    violations = run_check(tmp_path, manifest)

    assert len(violations) == 1
    assert violations[0].path == Path("tests/e2e/user/test_unregistered.py")
    assert "not registered in the closed existence scenario inventory" in violations[0].message


def test_reports_a_missing_evidence_file(tmp_path: Path) -> None:
    (tmp_path / "tests/e2e").mkdir(parents=True)
    manifest = _write_manifest(
        tmp_path,
        [
            _row(
                scenario_id="create-button-visible",
                path="tests/e2e/admin/test_missing.py",
                test_function="test_create_button_visible",
                disposition="migrated",
                stable_selectors=["create-button"],
            )
        ],
    )

    violations = run_check(tmp_path, manifest)

    assert any("evidence file does not exist" in violation.message for violation in violations)


def _row(
    *,
    scenario_id: str,
    path: str,
    test_function: str,
    disposition: str,
    stable_selectors: list[str] | None = None,
    handoff_owner: str | None = None,
    security_scenario: str | None = None,
    forbidden_url_part: str | None = None,
    required_redirect_url_part: str | None = None,
) -> dict[str, Any]:
    row: dict[str, Any] = {
        "scenario_id": scenario_id,
        "description": f"fixture scenario {scenario_id}",
        "path": path,
        "test_function": test_function,
        "disposition": disposition,
        "stable_selectors": stable_selectors or [],
        "reason": "fixture disposition reason",
    }
    if handoff_owner is not None:
        row["handoff_owner"] = handoff_owner
    if security_scenario is not None:
        row["security_scenario"] = security_scenario
    if forbidden_url_part is not None:
        row["forbidden_url_part"] = forbidden_url_part
    if required_redirect_url_part is not None:
        row["required_redirect_url_part"] = required_redirect_url_part
    return row


def _write_manifest(root: Path, scenarios: list[dict[str, Any]]) -> Path:
    manifest = root / "config/lint/e2e-existence-scenarios.json"
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text(json.dumps({"version": 1, "scenarios": scenarios}, indent=2), encoding="utf-8")
    return manifest


def _write_e2e_file(root: Path, relative_name: str, source: str) -> None:
    path = root / "tests/e2e" / relative_name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(source.lstrip(), encoding="utf-8")
