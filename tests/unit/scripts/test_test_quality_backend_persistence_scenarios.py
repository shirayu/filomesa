"""Tests for scripts.packages.test_quality.backend_persistence_scenarios."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.packages.test_quality.backend_persistence_scenarios import run_check
from tests.factories import validate_json_array, validate_json_object

MANIFEST_PATH = Path("config/lint/backend-persistence-scenarios.json")
EVIDENCE_PATH = Path("tests/integration/test_chat_session_delete_persistence_matrix.py")


def test_valid_manifest_passes(tmp_path: Path) -> None:
    _write_manifest(tmp_path, [_scenario()])
    _write_evidence(tmp_path, case_ids=["settled-selected-leaf"])

    assert run_check(tmp_path, MANIFEST_PATH) == []


def test_missing_selected_leaf_evidence_fails(tmp_path: Path) -> None:
    _write_manifest(tmp_path, [_scenario()])
    _write_evidence(tmp_path, case_ids=["settled-empty"])

    violations = run_check(tmp_path, MANIFEST_PATH)

    assert len(violations) == 1
    assert violations[0].path == EVIDENCE_PATH
    assert "evidence case id settled-selected-leaf is missing" in violations[0].message


def test_invalid_proof_layer_fails_schema_closed(tmp_path: Path) -> None:
    scenario = _scenario()
    scenario["required_proof_layers"] = ["line_coverage"]
    _write_manifest(tmp_path, [scenario])
    _write_evidence(tmp_path, case_ids=["settled-selected-leaf"])

    violations = run_check(tmp_path, MANIFEST_PATH)

    assert any(
        "required_proof_layers.0" in violation.message and "real_db_integration" in violation.message
        for violation in violations
    )


def test_duplicate_scenario_id_fails(tmp_path: Path) -> None:
    _write_manifest(tmp_path, [_scenario(), _scenario()])
    _write_evidence(tmp_path, case_ids=["settled-selected-leaf"])

    violations = run_check(tmp_path, MANIFEST_PATH)

    assert len(violations) == 1
    assert "duplicate backend persistence scenario id" in violations[0].message


def test_unknown_test_path_fails(tmp_path: Path) -> None:
    scenario = _scenario()
    evidence = validate_json_array(scenario["evidence"])
    evidence[0]["path"] = "tests/integration/test_missing_matrix.py"
    _write_manifest(tmp_path, [scenario])

    violations = run_check(tmp_path, MANIFEST_PATH)

    assert len(violations) == 1
    assert violations[0].path == Path("tests/integration/test_missing_matrix.py")
    assert "evidence file does not exist" in violations[0].message


def test_missing_test_function_fails(tmp_path: Path) -> None:
    _write_manifest(tmp_path, [_scenario()])
    _write_evidence(tmp_path, function_name="test_other_contract", case_ids=["settled-selected-leaf"])

    violations = run_check(tmp_path, MANIFEST_PATH)

    assert len(violations) == 1
    assert "evidence test function test_delete_session_for_user_persistence_matrix is missing" in violations[0].message


@pytest.mark.parametrize(
    ("field_level", "expected_location"),
    [
        pytest.param("root", "unexpected_root", id="root"),
        pytest.param("scenario", "scenarios.0.unexpected_scenario", id="scenario"),
        pytest.param("evidence", "scenarios.0.evidence.0.unexpected_evidence", id="evidence"),
    ],
)
def test_unknown_manifest_fields_fail_schema_closed(
    tmp_path: Path,
    field_level: str,
    expected_location: str,
) -> None:
    manifest = _manifest([_scenario()])
    _add_unknown_field(manifest, field_level)
    _write_manifest_payload(tmp_path, manifest)
    _write_evidence(tmp_path, case_ids=["settled-selected-leaf"])

    violations = run_check(tmp_path, MANIFEST_PATH)

    assert any(expected_location in violation.message for violation in violations)


def test_unsupported_manifest_version_fails_schema_closed(tmp_path: Path) -> None:
    manifest = _manifest([_scenario()])
    manifest["version"] = 2
    _write_manifest_payload(tmp_path, manifest)
    _write_evidence(tmp_path, case_ids=["settled-selected-leaf"])

    violations = run_check(tmp_path, MANIFEST_PATH)

    assert any("version" in violation.message for violation in violations)


def _scenario() -> dict[str, object]:
    return {
        "description": "Selected-leaf settlement database persistence scenario.",
        "evidence": [
            {
                "case_id": "settled-selected-leaf",
                "path": str(EVIDENCE_PATH),
                "policy": "integration",
                "reason": "Independent fixture reason.",
                "test_function": "test_delete_session_for_user_persistence_matrix",
            }
        ],
        "id": "session-delete-selected-leaf-settlement",
        "required_proof_layers": [
            "real_db_integration",
            "owner_scoped_repository_delete",
            "independent_sql_state_assertion",
        ],
    }


def _add_unknown_field(manifest: dict[str, object], field_level: str) -> None:
    if field_level == "root":
        manifest["unexpected_root"] = "ignored"
        return

    scenarios = validate_json_array(manifest["scenarios"])
    scenarios = [validate_json_object(scenario) for scenario in scenarios]
    if field_level == "scenario":
        scenarios[0]["unexpected_scenario"] = "ignored"
        return

    evidence = validate_json_array(scenarios[0]["evidence"])
    evidence = [validate_json_object(item) for item in evidence]
    evidence[0]["unexpected_evidence"] = "ignored"


def _write_manifest(tmp_path: Path, scenarios: list[dict[str, object]]) -> None:
    _write_manifest_payload(tmp_path, _manifest(scenarios))


def _manifest(scenarios: list[dict[str, object]]) -> dict[str, object]:
    return {"version": 1, "scenarios": scenarios}


def _write_manifest_payload(tmp_path: Path, payload: dict[str, object]) -> None:
    manifest_path = tmp_path / MANIFEST_PATH
    manifest_path.parent.mkdir(parents=True)
    manifest_path.write_text(json.dumps(payload), encoding="utf-8")


def _write_evidence(
    tmp_path: Path,
    *,
    function_name: str = "test_delete_session_for_user_persistence_matrix",
    case_ids: list[str],
) -> None:
    evidence_path = tmp_path / EVIDENCE_PATH
    evidence_path.parent.mkdir(parents=True)
    cases = ", ".join(repr(case_id) for case_id in case_ids)
    evidence_path.write_text(
        "\n".join(
            [
                "import pytest",
                "",
                f"@pytest.mark.parametrize('case_name', [{cases}])",
                f"async def {function_name}(case_name):",
                "    assert case_name",
                "",
            ]
        ),
        encoding="utf-8",
    )
