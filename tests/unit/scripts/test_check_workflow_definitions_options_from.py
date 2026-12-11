"""Tests for workflow selection options_from validation."""

from pathlib import Path

from scripts.lint.py.contracts import check_workflow_definitions_core
from tests.unit.scripts.conftest import WriteJsonPayload


def _payload_with_show_interaction(params: dict[str, object]) -> dict[str, object]:
    return {
        "schema_version": 4,
        "id": "00000000-0000-4000-8000-000000000001",
        "name": "selection options",
        "enabled": True,
        "events": [
            {
                "id": "e1",
                "trigger": "trigger.chat.session_opened",
                "steps": [{"type": "step.ui.show_interaction", "params": params}],
            }
        ],
    }


def test_allows_show_interaction_selection_options_from(tmp_path: Path, write_json_payload: WriteJsonPayload) -> None:
    path = tmp_path / "workflow.json"
    write_json_payload(
        path,
        _payload_with_show_interaction(
            {
                "interaction_id": "reply-suggestions",
                "interaction_kind": "selection",
                "component": "button_group",
                "label": "Reply suggestions",
                "options_from": {"var": "vars.suggestions"},
            }
        ),
    )

    issues = check_workflow_definitions_core.validate_file(path)

    assert issues == []


def test_rejects_selection_with_both_options_and_options_from(
    tmp_path: Path, write_json_payload: WriteJsonPayload
) -> None:
    path = tmp_path / "workflow.json"
    write_json_payload(
        path,
        _payload_with_show_interaction(
            {
                "interaction_id": "x",
                "interaction_kind": "selection",
                "component": "button_group",
                "label": "Pick one",
                "options": [{"label": "A", "value": "a"}],
                "options_from": {"var": "vars.options"},
            }
        ),
    )

    issues = check_workflow_definitions_core.validate_file(path)

    assert len(issues) == 1
    assert issues[0].field == "events[0].steps[0].params.options"
    assert "only one" in issues[0].message


def test_rejects_selection_with_invalid_options_from(tmp_path: Path, write_json_payload: WriteJsonPayload) -> None:
    path = tmp_path / "workflow.json"
    write_json_payload(
        path,
        _payload_with_show_interaction(
            {
                "interaction_id": "x",
                "interaction_kind": "selection",
                "component": "button_group",
                "label": "Pick one",
                "options_from": {"path": "vars.options"},
            }
        ),
    )

    issues = check_workflow_definitions_core.validate_file(path)

    assert len(issues) == 1
    assert issues[0].field == "events[0].steps[0].params.options_from"
    assert "var" in issues[0].message
