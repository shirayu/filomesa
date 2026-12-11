"""Tests for WorkflowDefinition core structure validation."""

from uuid import UUID

import pytest
from pydantic import ValidationError

from filomesa.domain.value_objects.workflow_definition import WorkflowDefinition
from tests.unit.domain.value_objects.conftest import minimal_event as _minimal_event
from tests.unit.domain.value_objects.conftest import minimal_workflow_definition as _minimal_workflow_definition

# ---------------------------------------------------------------------------
# Minimal structure
# ---------------------------------------------------------------------------


def test_load_minimal_workflow_definition_success() -> None:
    workflow = WorkflowDefinition.model_validate(_minimal_workflow_definition())

    assert workflow.schema_version == 4
    assert workflow.on_error == "continue"
    assert workflow.description is None
    assert len(workflow.events) == 1
    assert len(workflow.events[0].steps) == 1


def test_reject_top_level_trigger_field() -> None:
    """Top-level trigger field (v1 contract) must be rejected."""
    definition = _minimal_workflow_definition()
    definition["trigger"] = "trigger.chat.before_stream_start"

    with pytest.raises(ValidationError):
        WorkflowDefinition.model_validate(definition)


def test_reject_top_level_steps_field() -> None:
    """Top-level steps field (v1 contract) must be rejected."""
    definition = _minimal_workflow_definition()
    definition["steps"] = [{"type": "step.set.var", "params": {"name": "k", "value": "v"}}]

    with pytest.raises(ValidationError):
        WorkflowDefinition.model_validate(definition)


@pytest.mark.parametrize("version", ["2026-11-13 00:00 JST", "v2026-11-13 00:00"])
def test_rejects_preset_origin_with_invalid_version_format(version: str) -> None:
    definition = _minimal_workflow_definition()
    definition["preset_origin"] = {
        "preset_id": "ui/sample",
        "version": version,
        "source_fingerprint": "a" * 64,
    }

    with pytest.raises(ValidationError):
        WorkflowDefinition.model_validate(definition)


# ---------------------------------------------------------------------------
# schema_version
# ---------------------------------------------------------------------------


def test_reject_non_integer_schema_version_in_model_validate() -> None:
    definition = _minimal_workflow_definition()
    definition["schema_version"] = "3"

    with pytest.raises(ValidationError, match="schema_version must be an integer"):
        WorkflowDefinition.model_validate(definition)


def test_reject_schema_version_3_in_model_validate() -> None:
    definition = _minimal_workflow_definition()
    definition["schema_version"] = 3

    with pytest.raises(ValidationError, match="Unsupported workflow schema_version=3"):
        WorkflowDefinition.model_validate(definition)


def test_reject_bool_schema_version_in_model_validate() -> None:
    definition = _minimal_workflow_definition()
    definition["schema_version"] = True

    with pytest.raises(ValidationError, match="schema_version must be an integer"):
        WorkflowDefinition.model_validate(definition)


def test_accepts_and_round_trips_declared_workflow_inputs() -> None:
    definition = _minimal_workflow_definition()
    definition["inputs"] = {
        "language": {
            "type": "select",
            "label": "Language",
            "default": "ja",
            "options": [{"value": "ja", "label": "Japanese"}, {"value": "en", "label": "English"}],
        },
        "instructions": {
            "type": "textarea",
            "label": "Instructions",
            "default": "Be concise",
            "max_length": 100,
            "visible_if": {"input": "language", "equals": "en"},
        },
    }

    workflow = WorkflowDefinition.model_validate(definition)
    serialized = workflow.model_dump(mode="json")

    expected_inputs = {
        **definition["inputs"],
        "language": {**definition["inputs"]["language"], "visible_if": None},
    }
    assert serialized["inputs"] == expected_inputs
    assert WorkflowDefinition.model_validate(serialized) == workflow


def test_accepts_composer_model_id_contains_aliases() -> None:
    definition = _minimal_workflow_definition()
    definition["composer_visibility"] = {"model_id_contains": [" model-a ", "modela"]}

    workflow = WorkflowDefinition.model_validate(definition)

    assert workflow.model_dump(mode="json")["composer_visibility"] == {"model_id_contains": ["model-a", "modela"]}


@pytest.mark.parametrize("aliases", [[], [""], ["  "], ["modela", " MODELA "]])
def test_rejects_empty_or_duplicate_composer_model_id_aliases(aliases: list[str]) -> None:
    definition = _minimal_workflow_definition()
    definition["composer_visibility"] = {"model_id_contains": aliases}

    with pytest.raises(ValidationError):
        WorkflowDefinition.model_validate(definition)


def test_rejects_legacy_composer_model_match_contract() -> None:
    definition = _minimal_workflow_definition()
    definition["composer_visibility"] = {"model_match": {"mode": "regex", "patterns": ["model-?3"]}}

    with pytest.raises(ValidationError):
        WorkflowDefinition.model_validate(definition)


@pytest.mark.parametrize(
    ("input_definition", "message"),
    [
        (
            {"type": "select", "label": "Language", "default": "fr", "options": [{"value": "ja", "label": "Japanese"}]},
            "default must match",
        ),
        (
            {
                "type": "select",
                "label": "Language",
                "default": "ja",
                "options": [{"value": "ja", "label": "Japanese"}, {"value": "ja", "label": "Duplicate"}],
            },
            "must be unique",
        ),
        ({"type": "text", "label": "Name", "default": "too long", "max_length": 2}, "exceeds max_length"),
        ({"type": "text", "label": "Name", "default": "two\nlines", "max_length": 20}, "single line"),
    ],
)
def test_rejects_invalid_workflow_input_definition(input_definition: dict[str, object], message: str) -> None:
    definition = _minimal_workflow_definition()
    definition["inputs"] = {"choice": input_definition}

    with pytest.raises(ValidationError, match=message):
        WorkflowDefinition.model_validate(definition)


def test_rejects_template_reference_to_undeclared_input() -> None:
    definition = _minimal_workflow_definition()
    definition["events"] = [
        {
            "id": "e1",
            "trigger": "trigger.chat.before_stream_start",
            "steps": [{"type": "step.set.system", "params": {"content_template": "{{ inputs.language }}"}}],
        }
    ]

    with pytest.raises(ValidationError, match="undeclared workflow input: language"):
        WorkflowDefinition.model_validate(definition)


def test_rejects_cyclic_input_visibility_conditions() -> None:
    definition = _minimal_workflow_definition()
    definition["inputs"] = {
        "first": {
            "type": "select",
            "label": "First",
            "default": "yes",
            "options": [{"value": "yes", "label": "Yes"}],
            "visible_if": {"input": "second", "equals": "yes"},
        },
        "second": {
            "type": "select",
            "label": "Second",
            "default": "yes",
            "options": [{"value": "yes", "label": "Yes"}],
            "visible_if": {"input": "first", "equals": "yes"},
        },
    }

    with pytest.raises(ValidationError, match="must not contain cycles"):
        WorkflowDefinition.model_validate(definition)


# ---------------------------------------------------------------------------
# Workflow id
# ---------------------------------------------------------------------------


def test_reject_invalid_workflow_id_format() -> None:
    definition = _minimal_workflow_definition()
    definition["id"] = "workflow.invalid"

    with pytest.raises(ValidationError, match="Workflow id must be a UUID v4"):
        WorkflowDefinition.model_validate(definition)


def test_accept_workflow_id_when_uuid_instance_is_provided() -> None:
    definition = _minimal_workflow_definition()
    definition["id"] = UUID("00000000-0000-4000-8000-000000000001")

    workflow = WorkflowDefinition.model_validate(definition)

    assert workflow.id == UUID("00000000-0000-4000-8000-000000000001")


def test_reject_workflow_id_when_non_uuid_non_string_is_provided() -> None:
    definition = _minimal_workflow_definition()
    definition["id"] = 12345

    with pytest.raises(ValidationError, match="Workflow id must be a UUID v4"):
        WorkflowDefinition.model_validate(definition)


def test_reject_workflow_id_when_uuid_version_is_not_v4() -> None:
    definition = _minimal_workflow_definition()
    definition["id"] = "01953af6-bb6f-70f4-9f9f-34f10c4d8a9d"

    with pytest.raises(ValidationError, match="Workflow id must be a UUID v4"):
        WorkflowDefinition.model_validate(definition)


# ---------------------------------------------------------------------------
# description
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("Apply initial parameters.", "Apply initial parameters."),
        ("", None),
        ("   \n\t  ", None),
        ("  x  ", "x"),
        (None, None),
    ],
)
def test_description_normalization(value: str | None, expected: str | None) -> None:
    """Description should be trimmed and blank values normalized to None."""
    definition = _minimal_workflow_definition()
    definition["description"] = value

    workflow = WorkflowDefinition.model_validate(definition)

    assert workflow.description == expected


def test_reject_non_string_description_value() -> None:
    definition = _minimal_workflow_definition()
    definition["description"] = 123

    with pytest.raises(ValidationError, match="description must be a string"):
        WorkflowDefinition.model_validate(definition)


# ---------------------------------------------------------------------------
# Events
# ---------------------------------------------------------------------------


def test_accept_multiple_events() -> None:
    definition = _minimal_workflow_definition()
    definition["events"] = [
        {
            "id": "e1",
            "trigger": "trigger.chat.session_opened",
            "steps": [{"type": "step.set.var", "params": {"name": "a", "value": 1}}],
        },
        {
            "id": "e2",
            "trigger": "trigger.chat.workflow_ui_action",
            "steps": [{"type": "step.set.var", "params": {"name": "b", "value": 2}}],
        },
    ]

    workflow = WorkflowDefinition.model_validate(definition)

    assert len(workflow.events) == 2
    assert workflow.events[0].id == "e1"
    assert workflow.events[1].id == "e2"


def test_reject_empty_events_list() -> None:
    definition = _minimal_workflow_definition()
    definition["events"] = []

    with pytest.raises(ValidationError):
        WorkflowDefinition.model_validate(definition)


def test_reject_duplicate_event_ids() -> None:
    definition = _minimal_workflow_definition()
    definition["events"] = [
        {
            "id": "dup",
            "trigger": "trigger.chat.session_opened",
            "steps": [{"type": "step.set.var", "params": {"name": "a", "value": 1}}],
        },
        {
            "id": "dup",
            "trigger": "trigger.chat.workflow_ui_action",
            "steps": [{"type": "step.set.var", "params": {"name": "b", "value": 2}}],
        },
    ]

    with pytest.raises(ValidationError, match="Event id must be unique"):
        WorkflowDefinition.model_validate(definition)


def test_event_on_error_defaults_to_none() -> None:
    workflow = WorkflowDefinition.model_validate(_minimal_workflow_definition())

    assert workflow.events[0].on_error is None


def test_event_on_error_can_be_set() -> None:
    definition = _minimal_workflow_definition()
    definition["events"] = [{**_minimal_event(), "on_error": "fail"}]

    workflow = WorkflowDefinition.model_validate(definition)

    assert workflow.events[0].on_error == "fail"


def test_reject_invalid_event_trigger_format() -> None:
    definition = _minimal_workflow_definition()
    definition["events"] = [{**_minimal_event(), "trigger": "chat.before_stream_start"}]

    with pytest.raises(ValidationError, match="Trigger must match"):
        WorkflowDefinition.model_validate(definition)


def test_reject_unknown_event_trigger() -> None:
    definition = _minimal_workflow_definition()
    definition["events"] = [{**_minimal_event(), "trigger": "trigger.chat.future_event"}]

    with pytest.raises(ValidationError, match="Trigger is not allowed"):
        WorkflowDefinition.model_validate(definition)


# ---------------------------------------------------------------------------
# Steps (generic)
# ---------------------------------------------------------------------------


def test_event_steps_can_have_single_item() -> None:
    workflow = WorkflowDefinition.model_validate(_minimal_workflow_definition())

    assert workflow.events[0].steps[0].id == "s1"


def test_reject_duplicate_step_ids_across_events() -> None:
    definition = _minimal_workflow_definition()
    definition["events"] = [
        {
            "id": "e1",
            "trigger": "trigger.chat.session_opened",
            "steps": [{"id": "dup", "type": "step.set.var", "params": {"name": "a", "value": 1}}],
        },
        {
            "id": "e2",
            "trigger": "trigger.chat.workflow_ui_action",
            "steps": [{"id": "dup", "type": "step.set.var", "params": {"name": "b", "value": 2}}],
        },
    ]

    with pytest.raises(ValidationError, match="Step id must be unique across all events"):
        WorkflowDefinition.model_validate(definition)


def test_reject_duplicate_step_ids_within_same_event() -> None:
    definition = _minimal_workflow_definition()
    definition["events"] = [
        {
            "id": "e1",
            "trigger": "trigger.chat.session_opened",
            "steps": [
                {"id": "dup", "type": "step.set.var", "params": {"name": "a", "value": 1}},
                {"id": "dup", "type": "step.set.chat_params", "params": {"patch": {"temperature": 0.1}}},
            ],
        }
    ]

    with pytest.raises(ValidationError, match="Step id must be unique across all events"):
        WorkflowDefinition.model_validate(definition)


def test_reject_non_allowlisted_step_type() -> None:
    definition = _minimal_workflow_definition()
    definition["events"] = [{**_minimal_event(), "steps": [{"type": "step.unknown.action", "params": {}}]}]

    with pytest.raises(ValidationError):
        WorkflowDefinition.model_validate(definition)


def test_reject_step_type_with_invalid_format() -> None:
    definition = _minimal_workflow_definition()
    definition["events"] = [{**_minimal_event(), "steps": [{"type": "step-invalid", "params": {}}]}]

    with pytest.raises(ValidationError, match="Step type must match"):
        WorkflowDefinition.model_validate(definition)


# ---------------------------------------------------------------------------
# WorkflowEventDefinition.enabled
# ---------------------------------------------------------------------------


def test_event_enabled_defaults_to_true_when_omitted() -> None:
    workflow = WorkflowDefinition.model_validate(_minimal_workflow_definition())
    assert workflow.events[0].enabled is True


def test_event_enabled_false_is_accepted() -> None:
    definition = _minimal_workflow_definition()
    definition["events"] = [{**_minimal_event(), "enabled": False}]
    workflow = WorkflowDefinition.model_validate(definition)
    assert workflow.events[0].enabled is False


def test_event_enabled_true_is_accepted() -> None:
    definition = _minimal_workflow_definition()
    definition["events"] = [{**_minimal_event(), "enabled": True}]
    workflow = WorkflowDefinition.model_validate(definition)
    assert workflow.events[0].enabled is True
