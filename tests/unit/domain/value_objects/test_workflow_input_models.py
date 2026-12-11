"""Cross-input and template-reference contracts for workflow declarations."""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from filomesa.domain.value_objects.json_types import JsonObject
from filomesa.domain.value_objects.workflow_input_models import (
    WorkflowBooleanInput,
    WorkflowBooleanInputType,
    WorkflowInputColumn,
    WorkflowInputDefinition,
    WorkflowInputOption,
    WorkflowInputVisibleIf,
    WorkflowRowsInput,
    WorkflowRowsInputType,
    WorkflowSelectInput,
    WorkflowSelectInputType,
    WorkflowTextareaInput,
    WorkflowTextareaInputType,
    WorkflowTextInput,
    WorkflowTextInputType,
    validate_workflow_inputs,
)


def _select(*, visible_if: WorkflowInputVisibleIf | None = None) -> WorkflowSelectInput:
    return WorkflowSelectInput(
        type=WorkflowSelectInputType.SELECT,
        label="Language",
        default="en",
        options=[WorkflowInputOption(value="en", label="English")],
        visible_if=visible_if,
    )


def test_accepts_empty_select_value_for_unspecified_choice() -> None:
    workflow_input = WorkflowSelectInput(
        type=WorkflowSelectInputType.SELECT,
        label="Source language",
        default="",
        options=[
            WorkflowInputOption(value="", label="Auto-detect"),
            WorkflowInputOption(value="ja", label="Japanese"),
        ],
    )

    assert workflow_input.default == ""
    assert [option.value for option in workflow_input.options] == ["", "ja"]


def test_boolean_input_preserves_boolean_default_and_discriminator() -> None:
    workflow_input = WorkflowBooleanInput.model_validate(
        {"type": "boolean", "label": "Use conversation history", "default": True}
    )

    assert workflow_input.type is WorkflowBooleanInputType.BOOLEAN
    assert workflow_input.default is True


@pytest.mark.parametrize("default", [0, 1, "true", "false"])
def test_boolean_input_rejects_non_boolean_defaults(default: object) -> None:
    with pytest.raises(ValidationError):
        WorkflowBooleanInput.model_validate({"type": "boolean", "label": "Use history", "default": default})


@pytest.mark.parametrize(
    ("inputs", "expected"),
    [
        ({"Invalid": _select()}, "workflow input name is invalid: Invalid"),
        (
            {
                "language": _select(),
                "notes": WorkflowTextInput(
                    type=WorkflowTextInputType.TEXT,
                    label="Notes",
                    default="",
                    max_length=10,
                    visible_if=WorkflowInputVisibleIf(input="notes", equals="en"),
                ),
            },
            "visible_if must reference another select input",
        ),
        (
            {"language": _select(visible_if=WorkflowInputVisibleIf(input="language", equals="en"))},
            "visible_if must reference a different input",
        ),
        (
            {
                "language": _select(),
                "notes": WorkflowTextareaInput(
                    type=WorkflowTextareaInputType.TEXTAREA,
                    label="Notes",
                    default="",
                    max_length=10,
                    visible_if=WorkflowInputVisibleIf(input="language", equals="fr"),
                ),
            },
            "visible_if equals must match an option value",
        ),
    ],
)
def test_rejects_invalid_input_declarations(inputs: dict[str, WorkflowInputDefinition], expected: str) -> None:
    assert validate_workflow_inputs(inputs, []) == expected


def test_rejects_visibility_cycle_and_accepts_shared_acyclic_dependency() -> None:
    condition = WorkflowInputVisibleIf(input="language", equals="en")
    cyclic = {
        "first": _select(visible_if=WorkflowInputVisibleIf(input="second", equals="en")),
        "second": _select(visible_if=WorkflowInputVisibleIf(input="first", equals="en")),
    }
    acyclic = {
        "language": _select(),
        "first": WorkflowTextInput(
            type=WorkflowTextInputType.TEXT,
            label="First",
            default="",
            max_length=10,
            visible_if=condition,
        ),
        "second": WorkflowTextareaInput(
            type=WorkflowTextareaInputType.TEXTAREA,
            label="Second",
            default="",
            max_length=10,
            visible_if=condition,
        ),
    }

    assert validate_workflow_inputs(cyclic, []) == "workflow input visible_if conditions must not contain cycles"
    assert validate_workflow_inputs(acyclic, []) is None


@pytest.mark.parametrize(("default", "max_length"), [("too long", 2), ("😀", 1)])
def test_rejects_textarea_default_over_utf16_length_limit(default: str, max_length: int) -> None:
    with pytest.raises(ValidationError, match="textarea input default exceeds max_length"):
        WorkflowTextareaInput(
            type=WorkflowTextareaInputType.TEXTAREA,
            label="Notes",
            default=default,
            max_length=max_length,
        )


@pytest.mark.parametrize(
    ("template", "expected"),
    [
        ("{{ inputs }}", "workflow input template reference must be inputs.<name>"),
        ("{{ inputs.bad-name }}", "workflow input template reference must be inputs.<name>"),
        ("{{ inputs.missing }}", "template references undeclared workflow input: missing"),
    ],
)
def test_rejects_malformed_or_undeclared_input_template_reference(template: str, expected: str) -> None:
    assert validate_workflow_inputs({"language": _select()}, [{"nested": [template]}]) == expected


def test_template_validation_walks_nested_json_and_ignores_non_input_or_incomplete_expressions() -> None:
    nested: JsonObject = {"items": ["{{ user.name }}", "{{ inputs.language }}", "{{ inputs."], "count": 2}
    params: list[JsonObject] = [{"nested": nested}]

    assert validate_workflow_inputs({"language": _select()}, params) is None
    assert validate_workflow_inputs(None, []) is None


def test_structured_rows_declaration_matches_independent_contract_fixture() -> None:
    fixture_path = Path(__file__).parents[3] / "fixtures/workflow_inputs/structured_rows.json"
    fixture = json.loads(fixture_path.read_text())
    definition = WorkflowRowsInput.model_validate(fixture["declaration"])

    assert definition.type is WorkflowRowsInputType.ROWS
    assert [column.model_dump() for column in definition.columns] == [
        {"name": "source", "label": "Source", "required": True},
        {"name": "target", "label": "Target", "required": True},
        {"name": "note", "label": "Note", "required": False},
    ]
    assert fixture["expected_rows"] == [
        {"source": "cat", "target": "neko", "note": "animal"},
        {"source": "hello", "target": "hola"},
    ]
    assert fixture["expected_all_empty_rows"] == []
    assert fixture["invalid_required_input_rows"] == [{"source": "hello", "target": "", "note": "greeting"}]


@pytest.mark.parametrize(
    ("columns", "expected"),
    [
        ([{"name": "", "label": "Source"}], "String should have at least 1 character"),
        ([{"name": "source", "label": "Source"}, {"name": "source", "label": "Again"}], "unique"),
        ([], "at least 1 item"),
    ],
)
def test_structured_rows_reject_invalid_columns(columns: list[dict[str, object]], expected: str) -> None:
    with pytest.raises(ValidationError, match=expected):
        WorkflowRowsInput(
            type=WorkflowRowsInputType.ROWS,
            label="Glossary",
            columns=[WorkflowInputColumn.model_validate(column) for column in columns],
            default=[],
        )


def test_structured_rows_reject_default_with_missing_required_column() -> None:
    with pytest.raises(ValidationError, match="missing a required cell"):
        WorkflowRowsInput(
            type=WorkflowRowsInputType.ROWS,
            label="Glossary",
            columns=[
                WorkflowInputColumn(name="source", label="Source", required=True),
                WorkflowInputColumn(name="target", label="Target", required=True),
            ],
            default=[{"source": "cat"}],
        )


def test_structured_rows_reject_default_with_undeclared_column() -> None:
    with pytest.raises(ValidationError, match="contains undeclared columns"):
        WorkflowRowsInput(
            type=WorkflowRowsInputType.ROWS,
            label="Glossary",
            columns=[WorkflowInputColumn(name="source", label="Source")],
            default=[{"source": "cat", "unknown": "value"}],
        )


def test_structured_rows_accept_all_empty_default_row() -> None:
    definition = WorkflowRowsInput(
        type=WorkflowRowsInputType.ROWS,
        label="Glossary",
        columns=[
            WorkflowInputColumn(name="source", label="Source", required=True),
            WorkflowInputColumn(name="target", label="Target", required=True),
        ],
        default=[{"source": "", "target": ""}],
    )

    assert definition.default == [{"source": "", "target": ""}]
