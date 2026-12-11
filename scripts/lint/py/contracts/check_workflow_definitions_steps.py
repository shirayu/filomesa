"""Step-level runtime constraint validators for workflow definition linting."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import cast

from pydantic import BaseModel, ConfigDict

from filomesa.domain.value_objects.workflow_interaction_models import (
    InteractionComponent,
    InteractionKind,
    InteractionVariant,
)

WFL_RUNTIME_CONSTRAINT = "WFL030"

PAUSE_RESUME_GUARD_ERROR = (
    "step.control.pause_generation and step.control.resume_generation require step.guard.max_runs in the same workflow"
)
PAUSE_RESUME_GUARD_ORDER_ERROR = (
    "step.guard.max_runs must appear before step.control.pause_generation or step.control.resume_generation"
)
GUARD_MAX_RUNS_POSITIVE_ERROR = "step.guard.max_runs requires positive integer 'max_runs'"
LLM_TASK_MODEL_REQUIRED_ERROR = "step.run.llm_task requires non-empty 'model'"
LLM_TASK_PROMPT_REQUIRED_ERROR = "step.run.llm_task requires non-empty 'prompt_template'"
TRANSFORM_TEXT_OPERATIONS_REQUIRED_ERROR = "step.transform.text requires at least one operation"
TRANSFORM_TEXT_LIST_INPUT_REQUIRED_ERROR = "step.transform.text_list requires non-empty 'input'"
TRANSFORM_TEXT_LIST_SPLIT_ERROR = "step.transform.text_list requires split='lines'"
TRANSFORM_TEXT_LIST_MAX_ITEMS_ERROR = "step.transform.text_list max_items must be a positive integer"
SHOW_INTERACTION_ID_REQUIRED_ERROR = "step.ui.show_interaction requires non-empty 'interaction_id'"
SHOW_INTERACTION_KIND_REQUIRED_ERROR = "step.ui.show_interaction requires valid 'interaction_kind'"
SHOW_INTERACTION_COMPONENT_REQUIRED_ERROR = "step.ui.show_interaction requires valid 'component'"
SHOW_INTERACTION_LABEL_REQUIRED_ERROR = "step.ui.show_interaction requires string 'label'"
SHOW_INTERACTION_PAYLOAD_OBJECT_ERROR = "step.ui.show_interaction payload must be an object"
SHOW_INTERACTION_PAYLOAD_ACTION_REQUIRED_ERROR = "step.ui.show_interaction payload.action must be a non-empty string"
SHOW_INTERACTION_PAYLOAD_UNKNOWN_KEY_ERROR = "step.ui.show_interaction payload has unknown key"
SHOW_INTERACTION_INVALID_PAIR_ERROR = "step.ui.show_interaction has unsupported interaction_kind/component pair"
SHOW_INTERACTION_INVALID_VARIANT_ERROR = "step.ui.show_interaction 'variant' has unsupported value"
SHOW_INTERACTION_OPTIONS_REQUIRED_ERROR = (
    "step.ui.show_interaction 'selection' requires non-empty 'options' array or 'options_from'"
)
SHOW_INTERACTION_OPTIONS_EXCLUSIVE_ERROR = (
    "step.ui.show_interaction 'selection' allows only one of 'options' or 'options_from'"
)
SHOW_INTERACTION_OPTIONS_ITEM_ERROR = "step.ui.show_interaction 'options' items must have string 'label' and 'value'"
SHOW_INTERACTION_OPTIONS_FROM_ERROR = "step.ui.show_interaction 'options_from' must be { var: string }"
SHOW_INTERACTION_PAYLOAD_REJECTED_ERROR = (
    "step.ui.show_interaction 'selection'/'input' does not allow 'payload'; use 'options' or 'value' instead"
)
SHOW_INTERACTION_DISABLED_WARNING = (
    "step.ui.show_interaction 'disabled' should be boolean; non-boolean values are ignored and treated as false"
)
SHOW_INTERACTION_CLEAR_ON_ACTION_ERROR = "step.ui.show_interaction 'clear_on_action' must be boolean when provided"
SHOW_INTERACTION_STEP_RESULT_WARNING = (
    "step.ui.show_interaction is followed by a step that references step_result; "
    "the current interaction model has no wait-and-resume behavior, "
    "so downstream dependencies on UI interaction result may be misleading"
)
SET_COMPOSE_INPUT_TEXT_REQUIRED_ERROR = "step.ui.set_compose_input requires non-empty 'text_template'"
LLM_TASK_WITHOUT_GUARD_WARNING = (
    "step.run.llm_task without step.guard.max_runs or step.guard.cooldown"
    " — consider adding a guard to prevent runaway LLM calls"
)


class LintIssue(BaseModel):
    model_config = ConfigDict(frozen=True)

    code: str
    path: Path
    field: str
    message: str
    line: int = 1
    severity: str = "ERROR"

    def to_line(self) -> str:
        return f"{self.code} {self.path}:{self.line} {self.field} {self.message}"

    def to_human(self) -> str:
        return f"{self.code} {self.path} {self.field}: {self.message}"


def build_runtime_constraint_issue(path: Path, field: str, message: str) -> LintIssue:
    return LintIssue(code=WFL_RUNTIME_CONSTRAINT, path=path, field=field, message=message)


def build_runtime_constraint_warning(path: Path, field: str, message: str) -> LintIssue:
    return LintIssue(code=WFL_RUNTIME_CONSTRAINT, path=path, field=field, message=message, severity="WARNING")


def _is_non_empty_string(value: object) -> bool:
    return isinstance(value, str) and len(value.strip()) > 0


def _is_whole_template_string(value: object) -> bool:
    if not isinstance(value, str):
        return False
    stripped = value.strip()
    return stripped.startswith("{{") and stripped.endswith("}}")


VALID_INTERACTION_PAIRS: frozenset[tuple[str, str]] = frozenset(
    [
        (InteractionKind.ACTION, InteractionComponent.BUTTON),
        (InteractionKind.DISPLAY, InteractionComponent.NOTICE),
        (InteractionKind.CONFIRMATION, InteractionComponent.BUTTON),
        (InteractionKind.SELECTION, InteractionComponent.BUTTON_GROUP),
        (InteractionKind.INPUT, InteractionComponent.TEXT_INPUT),
    ]
)

_PAYLOAD_REJECTED_KINDS: frozenset[str] = frozenset([InteractionKind.SELECTION, InteractionKind.INPUT])


def _is_valid_interaction_kind(value: object) -> bool:
    return isinstance(value, str) and value in {item.value for item in InteractionKind}


def _is_valid_interaction_component(value: object) -> bool:
    return isinstance(value, str) and value in {item.value for item in InteractionComponent}


def _is_valid_interaction_variant(value: object) -> bool:
    return isinstance(value, str) and value in {item.value for item in InteractionVariant}


def contains_step_result_reference(value: object) -> bool:
    if isinstance(value, str):
        return "{{step_result." in value or "{{ step_result." in value
    if isinstance(value, Mapping):
        return any(contains_step_result_reference(item) for item in cast(Mapping[object, object], value).values())
    if isinstance(value, list):
        return any(contains_step_result_reference(item) for item in cast(list[object], value))
    return False


def validate_guard_max_runs_params(path: Path, field_prefix: str, params: Mapping[str, object]) -> list[LintIssue]:
    max_runs = params.get("max_runs")
    if isinstance(max_runs, int) and not isinstance(max_runs, bool) and max_runs > 0:
        return []
    return [build_runtime_constraint_issue(path, f"{field_prefix}.max_runs", GUARD_MAX_RUNS_POSITIVE_ERROR)]


def validate_llm_task_params(path: Path, field_prefix: str, params: Mapping[str, object]) -> list[LintIssue]:
    issues: list[LintIssue] = []
    if not _is_non_empty_string(params.get("model")):
        issues.append(build_runtime_constraint_issue(path, f"{field_prefix}.model", LLM_TASK_MODEL_REQUIRED_ERROR))
    if not _is_non_empty_string(params.get("prompt_template")):
        issues.append(
            build_runtime_constraint_issue(path, f"{field_prefix}.prompt_template", LLM_TASK_PROMPT_REQUIRED_ERROR)
        )
    return issues


def validate_transform_text_params(path: Path, field_prefix: str, params: Mapping[str, object]) -> list[LintIssue]:
    operations = params.get("operations")
    if isinstance(operations, list) and len(cast(list[object], operations)) > 0:
        return []
    return [
        build_runtime_constraint_issue(path, f"{field_prefix}.operations", TRANSFORM_TEXT_OPERATIONS_REQUIRED_ERROR)
    ]


def validate_transform_text_list_params(path: Path, field_prefix: str, params: Mapping[str, object]) -> list[LintIssue]:
    issues: list[LintIssue] = []
    if not _is_non_empty_string(params.get("input")):
        issues.append(
            build_runtime_constraint_issue(path, f"{field_prefix}.input", TRANSFORM_TEXT_LIST_INPUT_REQUIRED_ERROR)
        )
    if params.get("split") != "lines":
        issues.append(build_runtime_constraint_issue(path, f"{field_prefix}.split", TRANSFORM_TEXT_LIST_SPLIT_ERROR))
    max_items = params.get("max_items")
    if max_items is not None and not (
        (isinstance(max_items, int) and not isinstance(max_items, bool) and max_items > 0)
        or _is_whole_template_string(max_items)
    ):
        issues.append(
            build_runtime_constraint_issue(path, f"{field_prefix}.max_items", TRANSFORM_TEXT_LIST_MAX_ITEMS_ERROR)
        )
    return issues


def _validate_interaction_kind_component(
    path: Path, field_prefix: str, params: Mapping[str, object]
) -> list[LintIssue]:
    issues: list[LintIssue] = []
    kind = params.get("interaction_kind")
    component = params.get("component")
    if not _is_valid_interaction_kind(kind):
        issues.append(
            build_runtime_constraint_issue(
                path, f"{field_prefix}.interaction_kind", SHOW_INTERACTION_KIND_REQUIRED_ERROR
            )
        )
    if not _is_valid_interaction_component(component):
        issues.append(
            build_runtime_constraint_issue(path, f"{field_prefix}.component", SHOW_INTERACTION_COMPONENT_REQUIRED_ERROR)
        )
    if (
        _is_valid_interaction_kind(kind)
        and _is_valid_interaction_component(component)
        and (str(kind), str(component)) not in VALID_INTERACTION_PAIRS
    ):
        issues.append(
            build_runtime_constraint_issue(
                path, f"{field_prefix}.interaction_kind", SHOW_INTERACTION_INVALID_PAIR_ERROR
            )
        )
    return issues


def _validate_interaction_action_payload(path: Path, field_prefix: str, payload: object) -> list[LintIssue]:
    issues: list[LintIssue] = []
    if payload is None:
        return issues
    if not isinstance(payload, Mapping):
        issues.append(
            build_runtime_constraint_issue(path, f"{field_prefix}.payload", SHOW_INTERACTION_PAYLOAD_OBJECT_ERROR)
        )
        return issues
    payload_mapping = cast(Mapping[str, object], payload)
    for key in payload_mapping:
        if key != "action":
            issues.append(
                build_runtime_constraint_issue(
                    path,
                    f"{field_prefix}.payload.{key}",
                    f"{SHOW_INTERACTION_PAYLOAD_UNKNOWN_KEY_ERROR}: {key}",
                )
            )
    if not _is_non_empty_string(payload_mapping.get("action")):
        issues.append(
            build_runtime_constraint_issue(
                path, f"{field_prefix}.payload.action", SHOW_INTERACTION_PAYLOAD_ACTION_REQUIRED_ERROR
            )
        )
    return issues


def _validate_selection_options(path: Path, field_prefix: str, params: Mapping[str, object]) -> list[LintIssue]:
    options = params.get("options")
    options_from = params.get("options_from")
    if options is not None and options_from is not None:
        return [
            build_runtime_constraint_issue(path, f"{field_prefix}.options", SHOW_INTERACTION_OPTIONS_EXCLUSIVE_ERROR)
        ]
    if options_from is not None:
        if not (
            isinstance(options_from, Mapping)
            and _is_non_empty_string(cast(Mapping[str, object], options_from).get("var"))
        ):
            return [
                build_runtime_constraint_issue(
                    path, f"{field_prefix}.options_from", SHOW_INTERACTION_OPTIONS_FROM_ERROR
                )
            ]
        return []
    if not isinstance(options, list) or len(cast(list[object], options)) == 0:
        return [
            build_runtime_constraint_issue(path, f"{field_prefix}.options", SHOW_INTERACTION_OPTIONS_REQUIRED_ERROR)
        ]
    if any(
        not (
            isinstance(item, Mapping)
            and isinstance(cast(Mapping[str, object], item).get("label"), str)
            and isinstance(cast(Mapping[str, object], item).get("value"), str)
        )
        for item in cast(list[object], options)
    ):
        return [build_runtime_constraint_issue(path, f"{field_prefix}.options", SHOW_INTERACTION_OPTIONS_ITEM_ERROR)]
    return []


def validate_set_compose_input_params(path: Path, field_prefix: str, params: Mapping[str, object]) -> list[LintIssue]:
    if not _is_non_empty_string(params.get("text_template")):
        return [
            build_runtime_constraint_issue(path, f"{field_prefix}.text_template", SET_COMPOSE_INPUT_TEXT_REQUIRED_ERROR)
        ]
    return []


def validate_show_interaction_params(path: Path, field_prefix: str, params: Mapping[str, object]) -> list[LintIssue]:
    issues: list[LintIssue] = []
    if not _is_non_empty_string(params.get("interaction_id")):
        issues.append(
            build_runtime_constraint_issue(path, f"{field_prefix}.interaction_id", SHOW_INTERACTION_ID_REQUIRED_ERROR)
        )
    issues.extend(_validate_interaction_kind_component(path, field_prefix, params))
    variant = params.get("variant")
    if variant is not None and not _is_valid_interaction_variant(variant):
        issues.append(
            build_runtime_constraint_issue(path, f"{field_prefix}.variant", SHOW_INTERACTION_INVALID_VARIANT_ERROR)
        )
    if not isinstance(params.get("label"), str):
        issues.append(
            build_runtime_constraint_issue(path, f"{field_prefix}.label", SHOW_INTERACTION_LABEL_REQUIRED_ERROR)
        )
    kind = params.get("interaction_kind")
    if str(kind) in _PAYLOAD_REJECTED_KINDS:
        if params.get("payload") is not None:
            issues.append(
                build_runtime_constraint_issue(path, f"{field_prefix}.payload", SHOW_INTERACTION_PAYLOAD_REJECTED_ERROR)
            )
    else:
        issues.extend(_validate_interaction_action_payload(path, field_prefix, params.get("payload")))
    if str(kind) == InteractionKind.SELECTION:
        issues.extend(_validate_selection_options(path, field_prefix, params))
    disabled = params.get("disabled")
    if disabled is not None and not isinstance(disabled, bool):
        issues.append(
            build_runtime_constraint_warning(path, f"{field_prefix}.disabled", SHOW_INTERACTION_DISABLED_WARNING)
        )
    clear_on_action = params.get("clear_on_action")
    if clear_on_action is not None and not isinstance(clear_on_action, bool):
        issues.append(
            build_runtime_constraint_issue(
                path, f"{field_prefix}.clear_on_action", SHOW_INTERACTION_CLEAR_ON_ACTION_ERROR
            )
        )
    return issues
