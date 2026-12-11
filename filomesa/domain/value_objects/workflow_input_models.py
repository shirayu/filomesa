"""Workflow input declaration models and cross-input validation."""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator

from filomesa.domain.value_objects.json_types import JsonObject, JsonValue


class WorkflowSelectInputType(StrEnum):
    """Discriminator for select input definitions."""

    SELECT = "select"


class WorkflowTextInputType(StrEnum):
    """Discriminator for single-line text input definitions."""

    TEXT = "text"


class WorkflowTextareaInputType(StrEnum):
    """Discriminator for multi-line text input definitions."""

    TEXTAREA = "textarea"


class WorkflowRowsInputType(StrEnum):
    """Discriminator for a table-like list of structured workflow input rows."""

    ROWS = "rows"


class WorkflowBooleanInputType(StrEnum):
    """Discriminator for boolean toggle input definitions."""

    BOOLEAN = "boolean"


class WorkflowInputOption(BaseModel):
    """A user-visible option for a select workflow input."""

    model_config = ConfigDict(extra="forbid")

    value: str
    label: str = Field(min_length=1)


class WorkflowInputVisibleIf(BaseModel):
    """Visibility condition comparing another select input with one value."""

    model_config = ConfigDict(extra="forbid")

    input: str = Field(min_length=1)
    equals: str


class WorkflowSelectInput(BaseModel):
    """Select input with a required declared default."""

    model_config = ConfigDict(extra="forbid")

    type: WorkflowSelectInputType
    label: str = Field(min_length=1)
    default: str
    options: list[WorkflowInputOption] = Field(min_length=1)
    visible_if: WorkflowInputVisibleIf | None = None

    @model_validator(mode="after")
    def validate_select_values(self) -> WorkflowSelectInput:
        values = [option.value for option in self.options]
        if len(values) != len(set(values)):
            raise ValueError("select input option values must be unique")
        if self.default not in values:
            raise ValueError("select input default must match an option value")
        return self


class WorkflowTextInput(BaseModel):
    """Single-line text input with a UTF-16 length bound."""

    model_config = ConfigDict(extra="forbid")

    type: WorkflowTextInputType
    label: str = Field(min_length=1)
    default: str
    max_length: int = Field(ge=1, le=10_000)
    visible_if: WorkflowInputVisibleIf | None = None

    @model_validator(mode="after")
    def validate_text_value(self) -> WorkflowTextInput:
        if "\n" in self.default or "\r" in self.default:
            raise ValueError("text input default must be a single line")
        if len(self.default.encode("utf-16-le", errors="surrogatepass")) // 2 > self.max_length:
            raise ValueError("text input default exceeds max_length")
        return self


class WorkflowTextareaInput(BaseModel):
    """Multi-line text input with a UTF-16 length bound."""

    model_config = ConfigDict(extra="forbid")

    type: WorkflowTextareaInputType
    label: str = Field(min_length=1)
    default: str
    max_length: int = Field(ge=1, le=10_000)
    visible_if: WorkflowInputVisibleIf | None = None

    @model_validator(mode="after")
    def validate_text_value(self) -> WorkflowTextareaInput:
        if len(self.default.encode("utf-16-le", errors="surrogatepass")) // 2 > self.max_length:
            raise ValueError("textarea input default exceeds max_length")
        return self


class WorkflowInputColumn(BaseModel):
    """A string-valued column declared by a structured workflow input."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1)
    label: str = Field(min_length=1)
    required: bool = False


class WorkflowRowsInput(BaseModel):
    """Structured workflow input whose value is a list of declared string cells."""

    model_config = ConfigDict(extra="forbid")

    type: WorkflowRowsInputType
    label: str = Field(min_length=1)
    columns: list[WorkflowInputColumn] = Field(min_length=1)
    default: list[dict[str, str]]
    visible_if: WorkflowInputVisibleIf | None = None

    @model_validator(mode="after")
    def validate_column_names(self) -> WorkflowRowsInput:
        names = [column.name for column in self.columns]
        if len(names) != len(set(names)):
            raise ValueError("structured input column names must be unique")
        required_names = {column.name for column in self.columns if column.required}
        for row in self.default:
            if set(row) - set(names):
                raise ValueError("structured input default contains undeclared columns")
            if any(value != "" for value in row.values()) and any(not row.get(name) for name in required_names):
                raise ValueError("structured input default is missing a required cell")
        return self


class WorkflowBooleanInput(BaseModel):
    """Boolean toggle input with a required declared default."""

    model_config = ConfigDict(extra="forbid")

    type: WorkflowBooleanInputType
    label: str = Field(min_length=1)
    default: StrictBool
    visible_if: WorkflowInputVisibleIf | None = None


WorkflowInputDefinition = (
    WorkflowSelectInput | WorkflowTextInput | WorkflowTextareaInput | WorkflowRowsInput | WorkflowBooleanInput
)


def _is_valid_input_name(name: str) -> bool:
    if not name or not ("a" <= name[0] <= "z"):
        return False
    return all("a" <= char <= "z" or "0" <= char <= "9" or char == "_" for char in name[1:])


def _iter_template_strings(value: JsonValue) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, Mapping):
        for nested in value.values():
            yield from _iter_template_strings(nested)
    elif isinstance(value, list):
        for nested in value:
            yield from _iter_template_strings(nested)


def _iter_template_expressions(template: str) -> Iterator[str]:
    cursor = 0
    while True:
        start = template.find("{{", cursor)
        if start < 0:
            return
        end = template.find("}}", start + 2)
        if end < 0:
            return
        yield template[start + 2 : end].strip()
        cursor = end + 2


def _input_declaration_error(inputs: Mapping[str, WorkflowInputDefinition]) -> str | None:
    for name, definition in (inputs or {}).items():
        if not _is_valid_input_name(name):
            return f"workflow input name is invalid: {name}"
        condition = definition.visible_if
        if condition is None:
            continue
        condition_input = inputs.get(condition.input)
        if not isinstance(condition_input, WorkflowSelectInput):
            return "visible_if must reference another select input"
        if condition.input == name:
            return "visible_if must reference a different input"
        if condition.equals not in {option.value for option in condition_input.options}:
            return "visible_if equals must match an option value"
    return None


def _has_visibility_cycle(inputs: Mapping[str, WorkflowInputDefinition]) -> bool:
    visiting: set[str] = set()
    visited: set[str] = set()

    def visit_input(name: str) -> bool:
        if name in visiting:
            return True
        if name in visited:
            return False
        visiting.add(name)
        condition = inputs[name].visible_if
        has_cycle = condition is not None and visit_input(condition.input)
        visiting.remove(name)
        visited.add(name)
        return has_cycle

    return any(visit_input(name) for name in inputs)


def _template_reference_error(expression: str, declared: set[str]) -> str | None:
    parts = expression.split(".")
    if parts[0] != "inputs":
        return None
    if len(parts) != 2 or not _is_valid_input_name(parts[1]):
        return "workflow input template reference must be inputs.<name>"
    if parts[1] not in declared:
        return f"template references undeclared workflow input: {parts[1]}"
    return None


def _template_value_error(value: JsonValue, declared: set[str]) -> str | None:
    for template in _iter_template_strings(value):
        for expression in _iter_template_expressions(template):
            error = _template_reference_error(expression, declared)
            if error is not None:
                return error
    return None


def _input_template_error(step_params: Iterable[JsonObject], declared: set[str]) -> str | None:
    for params in step_params:
        for value in params.values():
            error = _template_value_error(value, declared)
            if error is not None:
                return error
    return None


def validate_workflow_inputs(
    inputs: Mapping[str, WorkflowInputDefinition] | None,
    step_params: Iterable[JsonObject],
) -> str | None:
    """Return the first input contract validation error, if any."""
    declarations = inputs or {}
    declaration_error = _input_declaration_error(declarations)
    if declaration_error:
        return declaration_error
    if _has_visibility_cycle(declarations):
        return "workflow input visible_if conditions must not contain cycles"
    return _input_template_error(step_params, set(declarations))
