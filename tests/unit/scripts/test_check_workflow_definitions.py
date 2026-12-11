"""Tests for workflow definition file validation (validate_file)."""

import json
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


class TestValidateFile:
    def test_allows_session_opened_trigger(self, tmp_path: Path, write_json_payload: WriteJsonPayload) -> None:
        path = tmp_path / "workflow.json"
        write_json_payload(path, _minimal_payload(trigger="trigger.chat.session_opened"))

        issues = check_workflow_definitions_core.validate_file(path)

        assert issues == []

    def test_allows_workflow_ui_action_trigger(self, tmp_path: Path, write_json_payload: WriteJsonPayload) -> None:
        path = tmp_path / "workflow.json"
        write_json_payload(path, _minimal_payload(trigger="trigger.chat.workflow_ui_action"))

        issues = check_workflow_definitions_core.validate_file(path)

        assert issues == []

    def test_allows_stream_finished_trigger(self, tmp_path: Path, write_json_payload: WriteJsonPayload) -> None:
        path = tmp_path / "workflow.json"
        write_json_payload(path, _minimal_payload(trigger="trigger.chat.stream_finished"))

        issues = check_workflow_definitions_core.validate_file(path)

        assert issues == []

    def test_classifies_non_integer_schema_version(self, tmp_path: Path, write_json_payload: WriteJsonPayload) -> None:
        path = tmp_path / "workflow.json"
        payload: dict[str, object] = {
            "schema_version": "3",
            "id": "00000000-0000-4000-8000-000000000001",
            "name": "set defaults",
            "enabled": True,
            "events": [
                {
                    "id": "e1",
                    "trigger": "trigger.chat.before_stream_start",
                    "steps": [{"type": "step.set.var", "params": {"key": "v"}}],
                }
            ],
        }
        write_json_payload(path, payload)

        issues = check_workflow_definitions_core.validate_file(path)

        assert len(issues) == 1
        assert issues[0].code == "WFL002"
        assert issues[0].field == "schema_version"

    def test_classifies_empty_events_list(self, tmp_path: Path, write_json_payload: WriteJsonPayload) -> None:
        path = tmp_path / "workflow.json"
        payload: dict[str, object] = {
            "schema_version": 4,
            "id": "00000000-0000-4000-8000-000000000001",
            "name": "set defaults",
            "enabled": True,
            "events": [],
        }
        write_json_payload(path, payload)

        issues = check_workflow_definitions_core.validate_file(path)

        assert len(issues) == 1
        assert issues[0].code == "WFL003"
        assert issues[0].field == "events"

    def test_classifies_invalid_workflow_id(self, tmp_path: Path, write_json_payload: WriteJsonPayload) -> None:
        path = tmp_path / "workflow.json"
        payload: dict[str, object] = {
            "schema_version": 4,
            "id": "bad",
            "name": "set defaults",
            "enabled": True,
            "events": [
                {
                    "id": "e1",
                    "trigger": "trigger.chat.before_stream_start",
                    "steps": [{"type": "step.set.var", "params": {"key": "v"}}],
                }
            ],
        }
        write_json_payload(path, payload)

        issues = check_workflow_definitions_core.validate_file(path)

        assert len(issues) == 1
        assert issues[0].code == "WFL010"
        assert issues[0].field == "id"

    def test_classifies_duplicated_step_id(self, tmp_path: Path, write_json_payload: WriteJsonPayload) -> None:
        path = tmp_path / "workflow.json"
        payload: dict[str, object] = {
            "schema_version": 4,
            "id": "00000000-0000-4000-8000-000000000001",
            "name": "set defaults",
            "enabled": True,
            "events": [
                {
                    "id": "e1",
                    "trigger": "trigger.chat.before_stream_start",
                    "steps": [
                        {"id": "dup", "type": "step.set.var", "params": {"key": "k1", "value": "v1"}},
                        {"id": "dup", "type": "step.set.var", "params": {"key": "k2", "value": "v2"}},
                    ],
                }
            ],
        }
        write_json_payload(path, payload)

        issues = check_workflow_definitions_core.validate_file(path)

        assert len(issues) == 1
        assert issues[0].code == "WFL011"
        assert issues[0].field == "steps.id"

    def test_rejects_pause_generation_without_guard_max_runs(
        self, tmp_path: Path, write_json_payload: WriteJsonPayload
    ) -> None:
        path = tmp_path / "workflow.json"
        payload = _with_steps(
            _minimal_payload(trigger="trigger.chat.stream_chunk_received"),
            [{"type": "step.control.pause_generation"}],
        )
        write_json_payload(path, payload)

        issues = check_workflow_definitions_core.validate_file(path)

        assert len(issues) == 1
        assert issues[0].code == "WFL030"
        assert issues[0].field == "events[0].steps"
        assert "require step.guard.max_runs" in issues[0].message

    def test_rejects_pause_generation_with_guard_after_pause(
        self, tmp_path: Path, write_json_payload: WriteJsonPayload
    ) -> None:
        path = tmp_path / "workflow.json"
        payload = _with_steps(
            _minimal_payload(trigger="trigger.chat.stream_chunk_received"),
            [
                {"type": "step.control.pause_generation"},
                {"type": "step.guard.max_runs", "params": {"max_runs": 3}},
            ],
        )
        write_json_payload(path, payload)

        issues = check_workflow_definitions_core.validate_file(path)

        assert len(issues) == 1
        assert issues[0].code == "WFL030"
        assert issues[0].field == "events[0].steps[1]"
        assert "must appear before" in issues[0].message

    def test_rejects_resume_generation_with_guard_after_resume(
        self, tmp_path: Path, write_json_payload: WriteJsonPayload
    ) -> None:
        path = tmp_path / "workflow.json"
        payload = _with_steps(
            _minimal_payload(trigger="trigger.chat.stream_chunk_received"),
            [
                {"type": "step.set.var", "params": {"key": "x"}},
                {"type": "step.control.resume_generation"},
                {"type": "step.guard.max_runs", "params": {"max_runs": 3}},
            ],
        )
        write_json_payload(path, payload)

        issues = check_workflow_definitions_core.validate_file(path)

        assert len(issues) == 1
        assert issues[0].code == "WFL030"
        assert issues[0].field == "events[0].steps[2]"
        assert "must appear before" in issues[0].message

    def test_allows_guard_before_pause_generation(self, tmp_path: Path, write_json_payload: WriteJsonPayload) -> None:
        path = tmp_path / "workflow.json"
        payload = _with_steps(
            _minimal_payload(trigger="trigger.chat.stream_chunk_received"),
            [
                {"type": "step.guard.max_runs", "params": {"max_runs": 3}},
                {"type": "step.control.pause_generation"},
                {"type": "step.control.resume_generation"},
            ],
        )
        write_json_payload(path, payload)

        issues = check_workflow_definitions_core.validate_file(path)

        assert issues == []

    def test_rejects_non_positive_guard_max_runs(self, tmp_path: Path, write_json_payload: WriteJsonPayload) -> None:
        path = tmp_path / "workflow.json"
        payload = _with_steps(
            _minimal_payload(),
            [{"type": "step.guard.max_runs", "params": {"max_runs": 0}}],
        )
        write_json_payload(path, payload)

        issues = check_workflow_definitions_core.validate_file(path)

        assert len(issues) == 1
        assert issues[0].code == "WFL030"
        assert issues[0].field == "events[0].steps[0].params.max_runs"
        assert issues[0].message == "step.guard.max_runs requires positive integer 'max_runs'"

    def test_rejects_llm_task_missing_required_params(
        self, tmp_path: Path, write_json_payload: WriteJsonPayload
    ) -> None:
        path = tmp_path / "workflow.json"
        payload = _with_steps(
            _minimal_payload(),
            [
                {"type": "step.guard.max_runs", "params": {"max_runs": 3}},
                {"type": "step.run.llm_task", "params": {"model": " ", "prompt_template": ""}},
            ],
        )
        write_json_payload(path, payload)

        issues = check_workflow_definitions_core.validate_file(path)

        assert len(issues) == 2
        assert issues[0].code == "WFL030"
        assert issues[0].field == "events[0].steps[1].params.model"
        assert issues[1].field == "events[0].steps[1].params.prompt_template"

    def test_reply_suggestions_sample_stops_workflow_on_llm_fallback(self) -> None:
        path = Path("examples/workflow/ui/reply-suggestions.json")
        payload = json.loads(path.read_text(encoding="utf-8"))

        steps = payload["events"][0]["steps"]
        llm_step = next(step for step in steps if step.get("id") == "run-suggestion-llm")

        assert llm_step["params"]["fallback"] == "stop_workflow"

    def test_rejects_transform_text_without_operations(
        self, tmp_path: Path, write_json_payload: WriteJsonPayload
    ) -> None:
        path = tmp_path / "workflow.json"
        payload = _with_steps(
            _minimal_payload(),
            [{"type": "step.transform.text", "params": {"input": "hello", "operations": []}}],
        )
        write_json_payload(path, payload)

        issues = check_workflow_definitions_core.validate_file(path)

        assert len(issues) == 1
        assert issues[0].code == "WFL030"
        assert issues[0].field == "events[0].steps[0].params.operations"
        assert issues[0].message == "step.transform.text requires at least one operation"

    def test_allows_transform_text_list_with_line_split(
        self, tmp_path: Path, write_json_payload: WriteJsonPayload
    ) -> None:
        path = tmp_path / "workflow.json"
        payload = _with_steps(
            _minimal_payload(),
            [
                {
                    "type": "step.transform.text_list",
                    "params": {"input": "{{vars.llm_output}}", "split": "lines", "max_items": 3},
                }
            ],
        )
        write_json_payload(path, payload)

        issues = check_workflow_definitions_core.validate_file(path)

        assert issues == []

    def test_rejects_transform_text_list_invalid_params(
        self, tmp_path: Path, write_json_payload: WriteJsonPayload
    ) -> None:
        path = tmp_path / "workflow.json"
        payload = _with_steps(
            _minimal_payload(),
            [{"type": "step.transform.text_list", "params": {"input": "", "split": "commas", "max_items": 0}}],
        )
        write_json_payload(path, payload)

        issues = check_workflow_definitions_core.validate_file(path)

        assert len(issues) == 3
        assert issues[0].field == "events[0].steps[0].params.input"
        assert issues[1].field == "events[0].steps[0].params.split"
        assert issues[2].field == "events[0].steps[0].params.max_items"

    def test_rejects_set_compose_input_missing_text_template(
        self, tmp_path: Path, write_json_payload: WriteJsonPayload
    ) -> None:
        path = tmp_path / "workflow.json"
        payload = _with_steps(
            _minimal_payload(trigger="trigger.chat.workflow_ui_action"),
            [{"type": "step.ui.set_compose_input", "params": {"text_template": ""}}],
        )
        write_json_payload(path, payload)

        issues = check_workflow_definitions_core.validate_file(path)

        assert len(issues) == 1
        assert issues[0].code == "WFL030"
        assert issues[0].field == "events[0].steps[0].params.text_template"
        assert issues[0].message == "step.ui.set_compose_input requires non-empty 'text_template'"

    def test_allows_set_compose_input_with_valid_text_template(
        self, tmp_path: Path, write_json_payload: WriteJsonPayload
    ) -> None:
        path = tmp_path / "workflow.json"
        payload = _with_steps(
            _minimal_payload(trigger="trigger.chat.workflow_ui_action"),
            [{"type": "step.ui.set_compose_input", "params": {"text_template": "{{event.interaction.value}}"}}],
        )
        write_json_payload(path, payload)

        issues = check_workflow_definitions_core.validate_file(path)

        assert issues == []

    def test_warns_llm_task_without_guard(self, tmp_path: Path, write_json_payload: WriteJsonPayload) -> None:
        path = tmp_path / "workflow.json"
        payload = _with_steps(
            _minimal_payload(),
            [{"type": "step.run.llm_task", "params": {"model": "claude-haiku-4-5-20251001", "prompt_template": "hi"}}],
        )
        write_json_payload(path, payload)

        issues = check_workflow_definitions_core.validate_file(path)

        assert len(issues) == 1
        assert issues[0].code == "WFL030"
        assert issues[0].severity == "WARNING"
        assert issues[0].field == "events[0].steps"
        assert "step.guard.max_runs or step.guard.cooldown" in issues[0].message

    def test_no_warning_llm_task_with_max_runs(self, tmp_path: Path, write_json_payload: WriteJsonPayload) -> None:
        path = tmp_path / "workflow.json"
        payload = _with_steps(
            _minimal_payload(),
            [
                {"type": "step.guard.max_runs", "params": {"max_runs": 3}},
                {
                    "type": "step.run.llm_task",
                    "params": {"model": "claude-haiku-4-5-20251001", "prompt_template": "hi"},
                },
            ],
        )
        write_json_payload(path, payload)

        issues = check_workflow_definitions_core.validate_file(path)

        assert not any("step.guard.max_runs or step.guard.cooldown" in i.message for i in issues)

    def test_no_warning_llm_task_with_cooldown(self, tmp_path: Path, write_json_payload: WriteJsonPayload) -> None:
        path = tmp_path / "workflow.json"
        payload = _with_steps(
            _minimal_payload(),
            [
                {"type": "step.guard.cooldown", "params": {"cooldown_ms": 5000}},
                {
                    "type": "step.run.llm_task",
                    "params": {"model": "claude-haiku-4-5-20251001", "prompt_template": "hi"},
                },
            ],
        )
        write_json_payload(path, payload)

        issues = check_workflow_definitions_core.validate_file(path)

        assert not any("step.guard.max_runs or step.guard.cooldown" in i.message for i in issues)

    def test_no_warning_without_llm_task(self, tmp_path: Path, write_json_payload: WriteJsonPayload) -> None:
        path = tmp_path / "workflow.json"
        payload = _with_steps(
            _minimal_payload(),
            [{"type": "step.set.var", "params": {"name": "x", "value": 1}}],
        )
        write_json_payload(path, payload)

        issues = check_workflow_definitions_core.validate_file(path)

        assert issues == []
