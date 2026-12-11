"""Tests for scripts.packages.test_quality.chat_scenario_coverage."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.packages.test_quality.chat_scenario_coverage import run_check
from tests.factories import validate_json_array, validate_json_object

MANIFEST_PATH = Path("config/lint/chat-scenario-coverage.json")
EVIDENCE_PATH = Path("frontend/src/features/chat/messages/hooks/__tests__/useMessageEditing.save.test.ts")
PYTHON_EVIDENCE_PATH = Path("tests/e2e/chat/test_stream_backed_acceptance.py")


def test_valid_manifest_passes(tmp_path: Path) -> None:
    _write_manifest(tmp_path, _required_scenarios())
    _write_evidence(tmp_path, test_name="production inline editor proof", case_id="assistant-edit-continue")

    assert run_check(tmp_path, MANIFEST_PATH) == []


def test_missing_evidence_case_id_fails(tmp_path: Path) -> None:
    _write_manifest(tmp_path, [_scenario()])
    _write_evidence(tmp_path, test_name="production inline editor proof", case_id="other-case")

    violations = run_check(tmp_path, MANIFEST_PATH)

    assert any(
        violation.path == EVIDENCE_PATH and "evidence case id assistant-edit-continue is missing" in violation.message
        for violation in violations
    )


def test_missing_proof_layer_fails(tmp_path: Path) -> None:
    scenario = _scenario()
    scenario["required_proof_layers"] = ["production_ui_wiring", "reload_parity"]
    _write_manifest(tmp_path, [scenario])
    _write_evidence(tmp_path, test_name="production inline editor proof", case_id="assistant-edit-continue")

    violations = run_check(tmp_path, MANIFEST_PATH)

    assert any(
        "missing evidence for proof layers" in violation.message and "reload_parity" in violation.message
        for violation in violations
    )


def test_helper_only_proof_does_not_count_as_production_ui(tmp_path: Path) -> None:
    scenario = _scenario()
    evidence = validate_json_array(scenario["evidence"])
    evidence = [validate_json_object(item) for item in evidence]
    evidence[0]["policy"] = "frontend_hook"
    _write_manifest(tmp_path, [scenario])
    _write_evidence(tmp_path, test_name="production inline editor proof", case_id="assistant-edit-continue")

    violations = run_check(tmp_path, MANIFEST_PATH)

    assert any(
        "production UI proof must use production_e2e or production_component evidence" in violation.message
        for violation in violations
    )


def test_representative_e2e_requires_production_e2e_evidence(tmp_path: Path) -> None:
    scenario = _scenario()
    scenario["e2e_policy"] = "representative"
    _write_manifest(tmp_path, [scenario])
    _write_evidence(tmp_path, test_name="production inline editor proof", case_id="assistant-edit-continue")

    violations = run_check(tmp_path, MANIFEST_PATH)

    assert any(
        "representative E2E policy must include production_e2e evidence" in violation.message
        for violation in violations
    )


def test_not_required_e2e_requires_reason(tmp_path: Path) -> None:
    scenario = _scenario()
    scenario.pop("e2e_reason")
    _write_manifest(tmp_path, [scenario])
    _write_evidence(tmp_path, test_name="production inline editor proof", case_id="assistant-edit-continue")

    violations = run_check(tmp_path, MANIFEST_PATH)

    assert any("not_required E2E policy must include e2e_reason" in violation.message for violation in violations)


def test_not_required_e2e_requires_non_e2e_proof(tmp_path: Path) -> None:
    scenario = _scenario()
    evidence = validate_json_array(scenario["evidence"])
    evidence = [validate_json_object(item) for item in evidence]
    evidence[0]["policy"] = "production_e2e"
    _write_manifest(tmp_path, [scenario])
    _write_evidence(tmp_path, test_name="production inline editor proof", case_id="assistant-edit-continue")

    violations = run_check(tmp_path, MANIFEST_PATH)

    assert any("not_required E2E policy must include non-E2E evidence" in violation.message for violation in violations)


def test_missing_required_scenario_id_fails(tmp_path: Path) -> None:
    scenarios = [
        scenario
        for scenario in _required_scenarios()
        if scenario["id"] != "assistant-edit-continue-terminal-replacement"
    ]
    _write_manifest(tmp_path, scenarios)
    _write_evidence(tmp_path, test_name="production inline editor proof", case_id="assistant-edit-continue")

    violations = run_check(tmp_path, MANIFEST_PATH)

    assert any(
        "missing required chat scenario ids" in violation.message
        and "assistant-edit-continue-terminal-replacement" in violation.message
        for violation in violations
    )


def test_invalid_policy_fails_schema_closed(tmp_path: Path) -> None:
    scenario = _scenario()
    evidence = validate_json_array(scenario["evidence"])
    evidence = [validate_json_object(item) for item in evidence]
    evidence[0]["policy"] = "helper_only"
    _write_manifest(tmp_path, [scenario])
    _write_evidence(tmp_path, test_name="production inline editor proof", case_id="assistant-edit-continue")

    violations = run_check(tmp_path, MANIFEST_PATH)

    assert any("production_component" in violation.message for violation in violations)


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
    _write_evidence(tmp_path, test_name="production inline editor proof", case_id="assistant-edit-continue")

    violations = run_check(tmp_path, MANIFEST_PATH)

    assert any(expected_location in violation.message for violation in violations)


def test_python_evidence_case_id_must_be_inside_target_test_function(tmp_path: Path) -> None:
    scenario = _scenario(evidence_path=PYTHON_EVIDENCE_PATH, test_name="test_target")
    _write_manifest(tmp_path, [scenario])
    _write_python_evidence(
        tmp_path,
        """
CHAT_SCENARIO_COVERAGE_CASE_IDS = ("assistant-edit-continue",)

def test_target() -> None:
    assert True
""",
    )

    violations = run_check(tmp_path, MANIFEST_PATH)

    assert any(
        violation.path == PYTHON_EVIDENCE_PATH
        and "evidence case id assistant-edit-continue is missing from test test_target" in violation.message
        for violation in violations
    )


def test_python_evidence_case_id_in_other_test_function_fails(tmp_path: Path) -> None:
    scenario = _scenario(evidence_path=PYTHON_EVIDENCE_PATH, test_name="test_target")
    _write_manifest(tmp_path, [scenario])
    _write_python_evidence(
        tmp_path,
        """
def test_other() -> None:
    "assistant-edit-continue"

def test_target() -> None:
    assert True
""",
    )

    violations = run_check(tmp_path, MANIFEST_PATH)

    assert any(
        violation.path == PYTHON_EVIDENCE_PATH
        and "evidence case id assistant-edit-continue is missing from test test_target" in violation.message
        for violation in violations
    )


def test_text_evidence_case_id_must_be_inside_target_test_block(tmp_path: Path) -> None:
    _write_manifest(tmp_path, [_scenario()])
    evidence_path = tmp_path / EVIDENCE_PATH
    evidence_path.parent.mkdir(parents=True)
    evidence_path.write_text(
        """
// chat-scenario-coverage: assistant-edit-continue
it("production inline editor proof", () => {
  expect(true).toBe(true);
});
""",
        encoding="utf-8",
    )

    violations = run_check(tmp_path, MANIFEST_PATH)

    assert any(
        violation.path == EVIDENCE_PATH
        and "evidence case id assistant-edit-continue is missing from test production inline editor proof"
        in violation.message
        for violation in violations
    )


def test_text_evidence_case_id_in_other_test_block_fails(tmp_path: Path) -> None:
    _write_manifest(tmp_path, [_scenario()])
    evidence_path = tmp_path / EVIDENCE_PATH
    evidence_path.parent.mkdir(parents=True)
    evidence_path.write_text(
        """
it("other proof", () => {
  "assistant-edit-continue";
});

it("production inline editor proof", () => {
  expect(true).toBe(true);
});
""",
        encoding="utf-8",
    )

    violations = run_check(tmp_path, MANIFEST_PATH)

    assert any(
        violation.path == EVIDENCE_PATH
        and "evidence case id assistant-edit-continue is missing from test production inline editor proof"
        in violation.message
        for violation in violations
    )


def _required_scenarios() -> list[dict[str, object]]:
    return [
        _scenario(scenario_id)
        for scenario_id in (
            "normal-send-terminal-saved-visible",
            "plain-continue-terminal-canonical-convergence",
            "stop-partial-terminal-saved-visible",
            "regenerate-terminal-saved-visible",
            "resend-terminal-saved-visible",
            "user-edit-submit-terminal-visible",
            "assistant-edit-continue-terminal-replacement",
            "source-delete-continuation-proof",
            "selected-model-stream-action-payload",
        )
    ]


def _scenario(
    scenario_id: str = "assistant-edit-continue-terminal-replacement",
    *,
    evidence_path: Path = EVIDENCE_PATH,
    test_name: str = "production inline editor proof",
) -> dict[str, object]:
    return {
        "description": "Assistant edit continue proof.",
        "e2e_policy": "not_required",
        "e2e_reason": "Focused production component proof is sufficient for this fixture.",
        "evidence": [
            {
                "case_id": "assistant-edit-continue",
                "path": str(evidence_path),
                "policy": "production_component",
                "proof_layers": ["production_ui_wiring"],
                "reason": "Fixture evidence.",
                "test_name": test_name,
            }
        ],
        "id": scenario_id,
        "required_proof_layers": ["production_ui_wiring"],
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


def _write_evidence(tmp_path: Path, *, test_name: str, case_id: str) -> None:
    evidence_path = tmp_path / EVIDENCE_PATH
    evidence_path.parent.mkdir(parents=True)
    evidence_path.write_text(f'it("{test_name}", () => {{ "{case_id}"; }});', encoding="utf-8")


def _write_python_evidence(tmp_path: Path, text: str) -> None:
    evidence_path = tmp_path / PYTHON_EVIDENCE_PATH
    evidence_path.parent.mkdir(parents=True)
    evidence_path.write_text(text, encoding="utf-8")
