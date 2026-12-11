"""Tests for individual step type validation within WorkflowDefinition."""

import pytest
from pydantic import ValidationError

from filomesa.domain.value_objects.workflow_definition import WorkflowDefinition
from tests.unit.domain.value_objects.conftest import minimal_event as _minimal_event
from tests.unit.domain.value_objects.conftest import minimal_workflow_definition as _minimal_workflow_definition


def _single_step_event(step: dict[str, object]) -> dict[str, object]:
    return {**_minimal_event(), "steps": [step]}


def _show_interaction_step(payload: object) -> dict[str, object]:
    return {
        "type": "step.ui.show_interaction",
        "params": {
            "interaction_id": "cta-1",
            "interaction_kind": "action",
            "component": "button",
            "label": "Run",
            "payload": payload,
        },
    }


# ---------------------------------------------------------------------------
# step.append.request_message
# ---------------------------------------------------------------------------


def test_accept_append_request_message_with_user_role() -> None:
    definition = _minimal_workflow_definition()
    definition["events"] = [
        _single_step_event(
            {
                "type": "step.append.request_message",
                "params": {"role": "user", "content_template": "Respond in JSON."},
            }
        )
    ]

    workflow = WorkflowDefinition.model_validate(definition)

    assert workflow.events[0].steps[0].type == "step.append.request_message"


def test_accept_append_request_message_with_assistant_role() -> None:
    definition = _minimal_workflow_definition()
    definition["events"] = [
        _single_step_event(
            {
                "type": "step.append.request_message",
                "params": {"role": "assistant", "content_template": "Sure, here is"},
            }
        )
    ]

    workflow = WorkflowDefinition.model_validate(definition)

    assert workflow.events[0].steps[0].type == "step.append.request_message"


def test_accept_provider_options_step_with_declared_generic_values() -> None:
    definition = _minimal_workflow_definition()
    definition["inputs"] = {
        "target": {"type": "text", "label": "Target", "default": "en", "max_length": 20},
        "glossary": {"type": "text", "label": "Glossary", "default": "", "max_length": 100},
    }
    definition["events"] = [
        _single_step_event(
            {
                "type": "step.set.provider_options",
                "params": {
                    "chat_template_kwargs": {
                        "custom_mode": "{{ inputs.target }}",
                        "glossary": [{"source": "cat", "target": "{{ inputs.glossary }}"}],
                    }
                },
            }
        )
    ]

    workflow = WorkflowDefinition.model_validate(definition)

    assert workflow.events[0].steps[0].type == "step.set.provider_options"


@pytest.mark.parametrize(
    "params",
    [
        {"chat_template_kwargs": {"future_model_option": "value"}},
        {"chat_template_kwargs": {"new_numeric_option": 4}},
        {"chat_template_kwargs": {}, "future_step_param": True},
    ],
)
def test_accept_provider_options_step_as_generic_workflow_json(params: dict[str, object]) -> None:
    definition = _minimal_workflow_definition()
    definition["events"] = [_single_step_event({"type": "step.set.provider_options", "params": params})]

    workflow = WorkflowDefinition.model_validate(definition)

    assert workflow.events[0].steps[0].params == params


def test_reject_append_request_message_with_system_role() -> None:
    definition = _minimal_workflow_definition()
    definition["events"] = [
        _single_step_event(
            {
                "type": "step.append.request_message",
                "params": {"role": "system", "content_template": "You are helpful."},
            }
        )
    ]

    with pytest.raises(ValidationError, match="role='system'"):
        WorkflowDefinition.model_validate(definition)


# ---------------------------------------------------------------------------
# step.ui.show_interaction
# ---------------------------------------------------------------------------


def test_accept_show_interaction_payload_with_action_only() -> None:
    definition = _minimal_workflow_definition()
    definition["events"] = [_single_step_event(_show_interaction_step({"action": "rewrite_as_checklist"}))]

    workflow = WorkflowDefinition.model_validate(definition)

    assert workflow.events[0].steps[0].params["payload"] == {"action": "rewrite_as_checklist"}


def test_accept_show_interaction_without_payload() -> None:
    definition = _minimal_workflow_definition()
    definition["events"] = [_single_step_event(_show_interaction_step(None))]

    workflow = WorkflowDefinition.model_validate(definition)

    assert workflow.events[0].steps[0].params["payload"] is None


def test_reject_show_interaction_payload_with_unknown_keys() -> None:
    definition = _minimal_workflow_definition()
    definition["events"] = [_single_step_event(_show_interaction_step({"source": "workflow"}))]

    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        WorkflowDefinition.model_validate(definition)


def test_reject_show_interaction_payload_when_not_object() -> None:
    definition = _minimal_workflow_definition()
    definition["events"] = [_single_step_event(_show_interaction_step("rewrite_as_checklist"))]

    with pytest.raises(ValidationError, match="payload must be an object"):
        WorkflowDefinition.model_validate(definition)


# ---------------------------------------------------------------------------
# step.ui.set_compose_input
# ---------------------------------------------------------------------------


def test_accept_set_compose_input_with_valid_text_template() -> None:
    definition = _minimal_workflow_definition()
    definition["events"] = [
        _single_step_event(
            {
                "type": "step.ui.set_compose_input",
                "params": {"text_template": "{{event.interaction.value}}"},
            }
        )
    ]

    workflow = WorkflowDefinition.model_validate(definition)

    assert workflow.events[0].steps[0].type == "step.ui.set_compose_input"
    assert workflow.events[0].steps[0].params["text_template"] == "{{event.interaction.value}}"


def test_reject_set_compose_input_with_missing_text_template() -> None:
    definition = _minimal_workflow_definition()
    definition["events"] = [
        _single_step_event(
            {
                "type": "step.ui.set_compose_input",
                "params": {},
            }
        )
    ]

    with pytest.raises(ValidationError, match="non-empty 'text_template'"):
        WorkflowDefinition.model_validate(definition)


def test_reject_set_compose_input_with_empty_text_template() -> None:
    definition = _minimal_workflow_definition()
    definition["events"] = [
        _single_step_event(
            {
                "type": "step.ui.set_compose_input",
                "params": {"text_template": "   "},
            }
        )
    ]

    with pytest.raises(ValidationError, match="non-empty 'text_template'"):
        WorkflowDefinition.model_validate(definition)


def test_reject_set_compose_input_with_non_string_text_template() -> None:
    definition = _minimal_workflow_definition()
    definition["events"] = [
        _single_step_event(
            {
                "type": "step.ui.set_compose_input",
                "params": {"text_template": 42},
            }
        )
    ]

    with pytest.raises(ValidationError, match="non-empty 'text_template'"):
        WorkflowDefinition.model_validate(definition)
