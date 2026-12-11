"""Core validation helpers for workflow definition linting."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from typing import cast

from pydantic import ValidationError

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.workflow_definition import (
    StepDefinition,
    WorkflowDefinition,
    load_workflow_definition,
    load_workflow_definitions,
)
from scripts.lint.py.contracts.check_workflow_definitions_steps import (
    LLM_TASK_WITHOUT_GUARD_WARNING,
    PAUSE_RESUME_GUARD_ERROR,
    PAUSE_RESUME_GUARD_ORDER_ERROR,
    SET_COMPOSE_INPUT_TEXT_REQUIRED_ERROR,
    SHOW_INTERACTION_PAYLOAD_ACTION_REQUIRED_ERROR,
    SHOW_INTERACTION_PAYLOAD_UNKNOWN_KEY_ERROR,
    SHOW_INTERACTION_STEP_RESULT_WARNING,
    WFL_RUNTIME_CONSTRAINT,
    LintIssue,
    build_runtime_constraint_issue,
    build_runtime_constraint_warning,
    contains_step_result_reference,
    validate_guard_max_runs_params,
    validate_llm_task_params,
    validate_set_compose_input_params,
    validate_show_interaction_params,
    validate_transform_text_list_params,
    validate_transform_text_params,
)

DEFAULT_EXCLUDED_DIRS, FORMAT_HUMAN, FORMAT_LINE = ("node_modules", "dist", "tmp"), "human", "line"

__all__ = [
    "DEFAULT_EXCLUDED_DIRS",
    "FORMAT_HUMAN",
    "FORMAT_LINE",
    "LintIssue",
    "WFL_RUNTIME_CONSTRAINT",
    "iter_files",
    "print_issues",
    "validate_file",
]


def _is_excluded_path(path: Path, excluded_dirs: set[str]) -> bool:
    return any(part in excluded_dirs for part in path.parts)


def iter_files(paths: Sequence[str], *, excluded_dirs: set[str]) -> list[Path]:
    files: list[Path] = []
    seen: set[Path] = set()
    for pattern in paths:
        for path in Path(".").glob(pattern):
            resolved = path.resolve()
            if resolved in seen or not path.is_file() or _is_excluded_path(path, excluded_dirs):
                continue
            seen.add(resolved)
            files.append(path)
    return sorted(files)


def _classify_validation_error(error: ValidationError) -> tuple[str, str]:
    for detail in error.errors():
        loc_tuple = detail.get("loc", ())
        error_type = detail.get("type")

        if "schema_version" in loc_tuple:
            return ("WFL002", "schema_version")
        if len(loc_tuple) > 0 and loc_tuple[0] == "events" and error_type == "too_short":
            return ("WFL003", "events")
        if loc_tuple == ("id",):
            return ("WFL010", "id")
        if loc_tuple == () and error_type == "value_error":
            return ("WFL011", "steps.id")

    return ("WFL001", "workflow")


def _extract_show_interaction_payload_issues(path: Path, error: ValidationError) -> list[LintIssue]:
    issues: list[LintIssue] = []
    for detail in error.errors():
        loc_tuple = detail.get("loc", ())
        error_type = detail.get("type")
        # v2: ("events", event_index, "steps", step_index, payload_key)
        if (
            len(loc_tuple) != 5
            or loc_tuple[0] != "events"
            or not isinstance(loc_tuple[1], int)
            or loc_tuple[2] != "steps"
            or not isinstance(loc_tuple[3], int)
        ):
            continue
        event_index = loc_tuple[1]
        step_index = loc_tuple[3]
        payload_key = loc_tuple[4]
        field_prefix = f"events[{event_index}].steps[{step_index}].params.payload"
        if error_type == "missing" and payload_key == "action":
            issues.append(
                build_runtime_constraint_issue(
                    path, f"{field_prefix}.action", SHOW_INTERACTION_PAYLOAD_ACTION_REQUIRED_ERROR
                )
            )
        elif error_type == "extra_forbidden" and isinstance(payload_key, str):
            issues.append(
                build_runtime_constraint_issue(
                    path,
                    f"{field_prefix}.{payload_key}",
                    f"{SHOW_INTERACTION_PAYLOAD_UNKNOWN_KEY_ERROR}: {payload_key}",
                )
            )
    return issues


def _extract_set_compose_input_issues(path: Path, error: ValidationError) -> list[LintIssue]:
    issues: list[LintIssue] = []
    for detail in error.errors():
        loc_tuple = detail.get("loc", ())
        msg = detail.get("msg", "")
        # loc: ("events", event_index, "steps", step_index) from model_validator
        if (
            len(loc_tuple) != 4
            or loc_tuple[0] != "events"
            or not isinstance(loc_tuple[1], int)
            or loc_tuple[2] != "steps"
            or not isinstance(loc_tuple[3], int)
        ):
            continue
        if "set_compose_input" not in msg:
            continue
        event_index = loc_tuple[1]
        step_index = loc_tuple[3]
        field_prefix = f"events[{event_index}].steps[{step_index}].params"
        issues.append(
            build_runtime_constraint_issue(path, f"{field_prefix}.text_template", SET_COMPOSE_INPUT_TEXT_REQUIRED_ERROR)
        )
    return issues


def _classify_model_error(error: AppException | ValidationError | ValueError) -> tuple[str, str]:
    if isinstance(error, ValidationError):
        return _classify_validation_error(error)

    message = str(error)
    if "schema_version" in message:
        return ("WFL002", "schema_version")
    if "Step id must be unique" in message or "Duplicated workflow id" in message:
        return ("WFL011", "steps.id")
    return ("WFL001", "workflow")


def validate_file(path: Path) -> list[LintIssue]:
    try:
        raw: object = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        return [LintIssue(code="WFL001", path=path, field="json", message=f"invalid JSON ({error})")]

    policy_issues: list[LintIssue] = []
    loaded: list[WorkflowDefinition]
    try:
        if isinstance(raw, list):
            loaded = load_workflow_definitions(cast(list[object], raw))
        elif isinstance(raw, dict):
            definition = cast(dict[str, object], raw)
            if path.parts[:2] == ("examples", "workflow"):
                if "preset_id" in definition and definition.get("enabled") is not True:
                    policy_issues.append(
                        LintIssue(
                            code="WFL031",
                            path=path,
                            field="enabled",
                            message="workflow catalog presets must be enabled when imported",
                        )
                    )
                for metadata_key in ("preset_id", "version", "update_note"):
                    definition.pop(metadata_key, None)
            loaded = [load_workflow_definition(definition)]
        else:
            return [
                LintIssue(code="WFL001", path=path, field="root", message="root must be object or array of objects")
            ]
    except ValidationError as error:
        payload_issues = _extract_show_interaction_payload_issues(path, error)
        if payload_issues:
            return payload_issues
        compose_issues = _extract_set_compose_input_issues(path, error)
        if compose_issues:
            return compose_issues
        code, field = _classify_model_error(error)
        return [LintIssue(code=code, path=path, field=field, message=str(error))]
    except (AppException, ValueError) as error:
        code, field = _classify_model_error(error)
        return [LintIssue(code=code, path=path, field=field, message=str(error))]

    return [*policy_issues, *_validate_runtime_constraints(path, loaded)]


_PAUSE_RESUME_TYPES = frozenset({"step.control.pause_generation", "step.control.resume_generation"})
_GUARD_TYPES = frozenset({"step.guard.max_runs", "step.guard.cooldown"})


def _check_pause_resume_guard(path: Path, event_prefix: str, steps: Sequence[StepDefinition]) -> list[LintIssue]:
    has_pause_or_resume = any(s.type in _PAUSE_RESUME_TYPES for s in steps)
    has_guard_max_runs = any(s.type == "step.guard.max_runs" for s in steps)

    if has_pause_or_resume and not has_guard_max_runs:
        return [build_runtime_constraint_issue(path, f"{event_prefix}.steps", PAUSE_RESUME_GUARD_ERROR)]
    if has_pause_or_resume and has_guard_max_runs:
        first_guard = next(i for i, s in enumerate(steps) if s.type == "step.guard.max_runs")
        first_pr = next(i for i, s in enumerate(steps) if s.type in _PAUSE_RESUME_TYPES)
        if first_guard > first_pr:
            return [
                build_runtime_constraint_issue(
                    path, f"{event_prefix}.steps[{first_guard}]", PAUSE_RESUME_GUARD_ORDER_ERROR
                )
            ]
    return []


def _check_llm_task_guard_coverage(path: Path, event_prefix: str, steps: Sequence[StepDefinition]) -> list[LintIssue]:
    has_llm_task = any(s.type == "step.run.llm_task" for s in steps)
    if not has_llm_task:
        return []
    has_guard = any(s.type in _GUARD_TYPES for s in steps)
    if has_guard:
        return []
    return [build_runtime_constraint_warning(path, f"{event_prefix}.steps", LLM_TASK_WITHOUT_GUARD_WARNING)]


def _check_step_params(path: Path, event_prefix: str, steps: Sequence[StepDefinition]) -> list[LintIssue]:
    issues: list[LintIssue] = []

    for step_index, step in enumerate(steps):
        field_prefix = f"{event_prefix}.steps[{step_index}].params"
        params = step.params

        if step.type == "step.guard.max_runs":
            issues.extend(validate_guard_max_runs_params(path, field_prefix, params))
        if step.type == "step.run.llm_task":
            issues.extend(validate_llm_task_params(path, field_prefix, params))
        if step.type == "step.transform.text":
            issues.extend(validate_transform_text_params(path, field_prefix, params))
        if step.type == "step.transform.text_list":
            issues.extend(validate_transform_text_list_params(path, field_prefix, params))
        if step.type == "step.ui.set_compose_input":
            issues.extend(validate_set_compose_input_params(path, field_prefix, params))
        if step.type == "step.ui.show_interaction":
            issues.extend(validate_show_interaction_params(path, field_prefix, params))
            next_idx = step_index + 1
            if next_idx < len(steps) and contains_step_result_reference(steps[next_idx].params):
                issues.append(
                    build_runtime_constraint_warning(
                        path, f"{event_prefix}.steps[{next_idx}].params", SHOW_INTERACTION_STEP_RESULT_WARNING
                    )
                )

    return issues


def _iter_runtime_constraint_issues(path: Path, workflow: WorkflowDefinition) -> list[LintIssue]:
    issues: list[LintIssue] = []
    for event_index, event in enumerate(workflow.events):
        event_prefix = f"events[{event_index}]"
        issues.extend(_check_pause_resume_guard(path, event_prefix, event.steps))
        issues.extend(_check_llm_task_guard_coverage(path, event_prefix, event.steps))
        issues.extend(_check_step_params(path, event_prefix, event.steps))
    return issues


def _validate_runtime_constraints(path: Path, workflows: Sequence[WorkflowDefinition]) -> list[LintIssue]:
    issues: list[LintIssue] = []
    for workflow in workflows:
        issues.extend(_iter_runtime_constraint_issues(path, workflow))
    return issues


def print_issues(issues: list[LintIssue], output_format: str) -> None:
    if output_format == FORMAT_LINE:
        for issue in issues:
            print(issue.to_line())
        return

    print("Workflow definition validation failed:")
    for issue in issues:
        print(f"- {issue.to_human()}")
