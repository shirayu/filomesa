"""Tests for step.ui.show_interaction validation."""

from pathlib import Path

from scripts.lint.py.contracts import check_workflow_definitions_core
from tests.unit.scripts.conftest import WriteJsonPayload


def _minimal_payload(*, trigger: str = "trigger.chat.before_stream_start") -> dict[str, object]:
    return {
        "schema_version": 4,
        "id": "00000000-0000-4000-8000-000000000001",
        "name": "set defaults",
        "enabled": True,
        "events": [
            {
                "id": "e1",
                "trigger": trigger,
                "steps": [{"type": "step.set.var", "params": {"key": "v"}}],
            }
        ],
    }


def _with_steps(payload: dict[str, object], steps: list[object]) -> dict[str, object]:
    import copy

    result = copy.deepcopy(payload)
    events = result["events"]
    assert isinstance(events, list)
    events[0]["steps"] = steps  # pyright: ignore[reportIndexIssue]  # dict[str, object] list item
    return result


class TestShowInteractionStep:
    def test_allows_show_interaction_with_required_params(
        self, tmp_path: Path, write_json_payload: WriteJsonPayload
    ) -> None:
        path = tmp_path / "workflow.json"
        payload = _with_steps(
            _minimal_payload(trigger="trigger.chat.session_opened"),
            [
                {
                    "type": "step.ui.show_interaction",
                    "params": {
                        "interaction_id": "welcome",
                        "interaction_kind": "display",
                        "component": "notice",
                        "label": "Welcome",
                    },
                }
            ],
        )
        write_json_payload(path, payload)

        issues = check_workflow_definitions_core.validate_file(path)

        assert issues == []

    def test_rejects_show_interaction_missing_required_params(
        self, tmp_path: Path, write_json_payload: WriteJsonPayload
    ) -> None:
        path = tmp_path / "workflow.json"
        payload = _with_steps(
            _minimal_payload(trigger="trigger.chat.session_opened"),
            [
                {
                    "type": "step.ui.show_interaction",
                    "params": {
                        "interaction_id": " ",
                        "interaction_kind": "invalid",
                        "component": "invalid",
                        "label": 123,
                    },
                }
            ],
        )
        write_json_payload(path, payload)

        issues = check_workflow_definitions_core.validate_file(path)

        assert len(issues) == 4
        assert [i.code for i in issues] == ["WFL030"] * 4
        assert [i.field for i in issues] == [
            "events[0].steps[0].params.interaction_id",
            "events[0].steps[0].params.interaction_kind",
            "events[0].steps[0].params.component",
            "events[0].steps[0].params.label",
        ]

    def test_warns_when_step_after_show_interaction_references_step_result(
        self, tmp_path: Path, write_json_payload: WriteJsonPayload
    ) -> None:
        path = tmp_path / "workflow.json"
        payload = _with_steps(
            _minimal_payload(trigger="trigger.chat.session_opened"),
            [
                {
                    "type": "step.ui.show_interaction",
                    "params": {
                        "interaction_id": "welcome",
                        "interaction_kind": "action",
                        "component": "button",
                        "label": "Continue",
                    },
                },
                {"type": "step.set.var", "params": {"name": "x", "value": "{{step_result.interaction_id}}"}},
            ],
        )
        write_json_payload(path, payload)

        issues = check_workflow_definitions_core.validate_file(path)

        assert len(issues) == 1
        assert issues[0].code == "WFL030"
        assert issues[0].severity == "WARNING"
        assert issues[0].field == "events[0].steps[1].params"
        assert "references step_result" in issues[0].message

    def test_warns_when_show_interaction_disabled_is_non_boolean(
        self, tmp_path: Path, write_json_payload: WriteJsonPayload
    ) -> None:
        path = tmp_path / "workflow.json"
        payload = _with_steps(
            _minimal_payload(trigger="trigger.chat.session_opened"),
            [
                {
                    "type": "step.ui.show_interaction",
                    "params": {
                        "interaction_id": "welcome",
                        "interaction_kind": "action",
                        "component": "button",
                        "label": "Continue",
                        "disabled": "yes",
                    },
                }
            ],
        )
        write_json_payload(path, payload)

        issues = check_workflow_definitions_core.validate_file(path)

        assert len(issues) == 1
        assert issues[0].code == "WFL030"
        assert issues[0].severity == "WARNING"
        assert issues[0].field == "events[0].steps[0].params.disabled"
        assert "treated as false" in issues[0].message

    def test_allows_show_interaction_clear_on_action_false(
        self, tmp_path: Path, write_json_payload: WriteJsonPayload
    ) -> None:
        path = tmp_path / "workflow.json"
        payload = _with_steps(
            _minimal_payload(trigger="trigger.chat.session_opened"),
            [
                {
                    "type": "step.ui.show_interaction",
                    "params": {
                        "interaction_id": "reply-suggestions",
                        "interaction_kind": "selection",
                        "component": "button_group",
                        "label": "Reply suggestions",
                        "clear_on_action": False,
                        "options": [{"label": "Tell me more", "value": "Tell me more"}],
                    },
                }
            ],
        )
        write_json_payload(path, payload)

        issues = check_workflow_definitions_core.validate_file(path)

        assert issues == []

    def test_rejects_show_interaction_clear_on_action_non_boolean(
        self, tmp_path: Path, write_json_payload: WriteJsonPayload
    ) -> None:
        path = tmp_path / "workflow.json"
        payload = _with_steps(
            _minimal_payload(trigger="trigger.chat.session_opened"),
            [
                {
                    "type": "step.ui.show_interaction",
                    "params": {
                        "interaction_id": "reply-suggestions",
                        "interaction_kind": "selection",
                        "component": "button_group",
                        "label": "Reply suggestions",
                        "clear_on_action": "false",
                        "options": [{"label": "Tell me more", "value": "Tell me more"}],
                    },
                }
            ],
        )
        write_json_payload(path, payload)

        issues = check_workflow_definitions_core.validate_file(path)

        assert len(issues) == 1
        assert issues[0].code == "WFL030"
        assert issues[0].severity == "ERROR"
        assert issues[0].field == "events[0].steps[0].params.clear_on_action"
        assert "clear_on_action" in issues[0].message

    def test_rejects_show_interaction_payload_unknown_keys(
        self, tmp_path: Path, write_json_payload: WriteJsonPayload
    ) -> None:
        path = tmp_path / "workflow.json"
        payload = _with_steps(
            _minimal_payload(trigger="trigger.chat.session_opened"),
            [
                {
                    "type": "step.ui.show_interaction",
                    "params": {
                        "interaction_id": "welcome",
                        "interaction_kind": "action",
                        "component": "button",
                        "label": "Continue",
                        "payload": {"source": "workflow"},
                    },
                }
            ],
        )
        write_json_payload(path, payload)

        issues = check_workflow_definitions_core.validate_file(path)

        assert len(issues) == 2
        assert [(i.field, i.message) for i in issues] == [
            (
                "events[0].steps[0].params.payload.action",
                "step.ui.show_interaction payload.action must be a non-empty string",
            ),
            ("events[0].steps[0].params.payload.source", "step.ui.show_interaction payload has unknown key: source"),
        ]

    def test_allows_show_interaction_confirmation_button(
        self, tmp_path: Path, write_json_payload: WriteJsonPayload
    ) -> None:
        path = tmp_path / "workflow.json"
        payload = _with_steps(
            _minimal_payload(trigger="trigger.chat.session_opened"),
            [
                {
                    "type": "step.ui.show_interaction",
                    "params": {
                        "interaction_id": "confirm-delete",
                        "interaction_kind": "confirmation",
                        "component": "button",
                        "label": "Delete chat",
                        "variant": "destructive",
                        "description": "This action cannot be undone.",
                        "payload": {"action": "confirm_delete"},
                    },
                }
            ],
        )
        write_json_payload(path, payload)

        issues = check_workflow_definitions_core.validate_file(path)

        assert issues == []

    def test_rejects_show_interaction_invalid_pair(self, tmp_path: Path, write_json_payload: WriteJsonPayload) -> None:
        path = tmp_path / "workflow.json"
        payload = _with_steps(
            _minimal_payload(trigger="trigger.chat.session_opened"),
            [
                {
                    "type": "step.ui.show_interaction",
                    "params": {
                        "interaction_id": "x",
                        "interaction_kind": "confirmation",
                        "component": "notice",
                        "label": "Hello",
                    },
                }
            ],
        )
        write_json_payload(path, payload)

        issues = check_workflow_definitions_core.validate_file(path)

        assert len(issues) == 1
        assert issues[0].field == "events[0].steps[0].params.interaction_kind"
        assert "unsupported interaction_kind/component pair" in issues[0].message

    def test_rejects_show_interaction_invalid_variant(
        self, tmp_path: Path, write_json_payload: WriteJsonPayload
    ) -> None:
        path = tmp_path / "workflow.json"
        payload = _with_steps(
            _minimal_payload(trigger="trigger.chat.session_opened"),
            [
                {
                    "type": "step.ui.show_interaction",
                    "params": {
                        "interaction_id": "x",
                        "interaction_kind": "action",
                        "component": "button",
                        "label": "Click",
                        "variant": "outline",
                    },
                }
            ],
        )
        write_json_payload(path, payload)

        issues = check_workflow_definitions_core.validate_file(path)

        assert len(issues) == 1
        assert issues[0].field == "events[0].steps[0].params.variant"
        assert "unsupported value" in issues[0].message

    def test_allows_show_interaction_selection_button_group(
        self, tmp_path: Path, write_json_payload: WriteJsonPayload
    ) -> None:
        path = tmp_path / "workflow.json"
        payload = _with_steps(
            _minimal_payload(trigger="trigger.chat.session_opened"),
            [
                {
                    "type": "step.ui.show_interaction",
                    "params": {
                        "interaction_id": "lang-picker",
                        "interaction_kind": "selection",
                        "component": "button_group",
                        "label": "Choose language",
                        "options": [
                            {"label": "Japanese", "value": "ja"},
                            {"label": "English", "value": "en"},
                        ],
                    },
                }
            ],
        )
        write_json_payload(path, payload)

        issues = check_workflow_definitions_core.validate_file(path)

        assert issues == []

    def test_allows_show_interaction_input_text_input(
        self, tmp_path: Path, write_json_payload: WriteJsonPayload
    ) -> None:
        path = tmp_path / "workflow.json"
        payload = _with_steps(
            _minimal_payload(trigger="trigger.chat.session_opened"),
            [
                {
                    "type": "step.ui.show_interaction",
                    "params": {
                        "interaction_id": "persona-input",
                        "interaction_kind": "input",
                        "component": "text_input",
                        "label": "Enter persona name",
                        "placeholder": "e.g. Socrates",
                    },
                }
            ],
        )
        write_json_payload(path, payload)

        issues = check_workflow_definitions_core.validate_file(path)

        assert issues == []

    def test_rejects_selection_missing_options(self, tmp_path: Path, write_json_payload: WriteJsonPayload) -> None:
        path = tmp_path / "workflow.json"
        payload = _with_steps(
            _minimal_payload(trigger="trigger.chat.session_opened"),
            [
                {
                    "type": "step.ui.show_interaction",
                    "params": {
                        "interaction_id": "x",
                        "interaction_kind": "selection",
                        "component": "button_group",
                        "label": "Pick one",
                    },
                }
            ],
        )
        write_json_payload(path, payload)

        issues = check_workflow_definitions_core.validate_file(path)

        assert len(issues) == 1
        assert issues[0].field == "events[0].steps[0].params.options"
        assert "non-empty" in issues[0].message

    def test_rejects_selection_options_missing_fields(
        self, tmp_path: Path, write_json_payload: WriteJsonPayload
    ) -> None:
        path = tmp_path / "workflow.json"
        payload = _with_steps(
            _minimal_payload(trigger="trigger.chat.session_opened"),
            [
                {
                    "type": "step.ui.show_interaction",
                    "params": {
                        "interaction_id": "x",
                        "interaction_kind": "selection",
                        "component": "button_group",
                        "label": "Pick one",
                        "options": [{"label": "Only label, no value"}],
                    },
                }
            ],
        )
        write_json_payload(path, payload)

        issues = check_workflow_definitions_core.validate_file(path)

        assert len(issues) == 1
        assert issues[0].field == "events[0].steps[0].params.options"
        assert "label" in issues[0].message and "value" in issues[0].message

    def test_rejects_selection_with_payload(self, tmp_path: Path, write_json_payload: WriteJsonPayload) -> None:
        path = tmp_path / "workflow.json"
        payload = _with_steps(
            _minimal_payload(trigger="trigger.chat.session_opened"),
            [
                {
                    "type": "step.ui.show_interaction",
                    "params": {
                        "interaction_id": "x",
                        "interaction_kind": "selection",
                        "component": "button_group",
                        "label": "Pick one",
                        "options": [{"label": "A", "value": "a"}],
                        "payload": {"action": "do_something"},
                    },
                }
            ],
        )
        write_json_payload(path, payload)

        issues = check_workflow_definitions_core.validate_file(path)

        assert len(issues) == 1
        assert issues[0].field == "events[0].steps[0].params.payload"
        assert "does not allow" in issues[0].message

    def test_rejects_input_with_payload(self, tmp_path: Path, write_json_payload: WriteJsonPayload) -> None:
        path = tmp_path / "workflow.json"
        payload = _with_steps(
            _minimal_payload(trigger="trigger.chat.session_opened"),
            [
                {
                    "type": "step.ui.show_interaction",
                    "params": {
                        "interaction_id": "x",
                        "interaction_kind": "input",
                        "component": "text_input",
                        "label": "Enter text",
                        "payload": {"action": "do_something"},
                    },
                }
            ],
        )
        write_json_payload(path, payload)

        issues = check_workflow_definitions_core.validate_file(path)

        assert len(issues) == 1
        assert issues[0].field == "events[0].steps[0].params.payload"
        assert "does not allow" in issues[0].message
