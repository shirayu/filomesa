"""Core helpers for workflow sample coverage linting."""

from __future__ import annotations

import json
from collections.abc import Sequence
from enum import StrEnum
from pathlib import Path
from typing import cast

from pydantic import BaseModel

FORMAT_HUMAN, FORMAT_LINE = "human", "line"


class CoverageCategory(StrEnum):
    TRIGGER = "trigger"
    STEP = "step"
    UI_PAIR = "ui_pair"


class HitCategory(StrEnum):
    TRIGGER = "trigger"
    STEP = "step"
    UI_PAIR = "ui_pair"
    PATTERN = "pattern"


class CoverageStatus(StrEnum):
    REQUIRED = "required"
    RECOMMENDED = "recommended"
    EXCLUDED = "excluded"


class IssueCode(StrEnum):
    MISSING_REQUIRED_TRIGGER = "WSC001"
    MISSING_REQUIRED_STEP = "WSC002"
    MISSING_REQUIRED_UI_PAIR = "WSC003"
    MISSING_RECOMMENDED = "WSC010"
    READ_ERROR = "WSC900"
    POLICY_MISMATCH = "WSC901"


class IssueSeverity(StrEnum):
    ERROR = "ERROR"
    WARNING = "WARNING"


class CoverageItem(BaseModel):
    category: CoverageCategory
    name: str
    status: CoverageStatus
    reason: str | None = None


class CoverageHit(BaseModel):
    category: HitCategory
    item: str
    path: Path
    workflow_id: str | None = None
    event_id: str | None = None
    step_id: str | None = None


class CoverageIssue(BaseModel):
    code: IssueCode
    severity: IssueSeverity
    category: str
    item: str
    message: str
    path: Path | None = None

    def to_line(self) -> str:
        location = str(self.path) if self.path is not None else "-"
        return f"{self.code} {location}:1 {self.category} {self.item} {self.message}"

    def to_human(self) -> str:
        location = f"{self.path}: " if self.path is not None else ""
        return f"{self.severity} {self.code} {location}{self.category} {self.item}: {self.message}"


class CoverageReport(BaseModel):
    files: list[Path]
    hits: list[CoverageHit]
    read_issues: list[CoverageIssue]


class CoveragePolicy(BaseModel):
    items: list[CoverageItem]


def iter_files(paths: Sequence[str]) -> list[Path]:
    files: list[Path] = []
    seen: set[Path] = set()
    for pattern in paths:
        for path in Path(".").glob(pattern):
            resolved = path.resolve()
            if resolved in seen or not path.is_file():
                continue
            seen.add(resolved)
            files.append(path)
    return sorted(files)


def _read_issue(path: Path, message: str) -> CoverageIssue:
    return CoverageIssue(
        code=IssueCode.READ_ERROR,
        severity=IssueSeverity.ERROR,
        category="read",
        item="json",
        path=path,
        message=message,
    )


def _as_object(value: object) -> dict[str, object] | None:
    if isinstance(value, dict):
        return cast(dict[str, object], value)
    return None


def _as_list(value: object) -> list[object]:
    if isinstance(value, list):
        return cast(list[object], value)
    return []


def _as_str(value: object) -> str | None:
    return value if isinstance(value, str) else None


def _iter_workflow_objects(raw: object) -> list[dict[str, object]] | None:
    if isinstance(raw, list):
        workflows: list[dict[str, object]] = []
        raw_items = cast(list[object], raw)
        for item in raw_items:
            workflow = _as_object(item)
            if workflow is None:
                return None
            workflows.append(workflow)
        return workflows
    workflow = _as_object(raw)
    if workflow is not None:
        return [workflow]
    return None


def _add_pattern_hits(
    hits: list[CoverageHit],
    path: Path,
    workflow_id: str | None,
    event_id: str | None,
    step_id: str | None,
    step_type: str,
    params: dict[str, object],
) -> None:
    if step_type == "step.set.chat_prompt_config":
        patch = _as_object(params.get("patch"))
        if patch is not None and _as_str(patch.get("manual_prompt_template")) is not None:
            hits.append(
                CoverageHit(
                    category=HitCategory.PATTERN,
                    item="step.set.chat_prompt_config.patch.manual_prompt_template",
                    path=path,
                    workflow_id=workflow_id,
                    event_id=event_id,
                    step_id=step_id,
                )
            )
    if step_type == "step.run.llm_task" and _as_str(params.get("fallback")) is not None:
        hits.append(
            CoverageHit(
                category=HitCategory.PATTERN,
                item="step.run.llm_task.fallback",
                path=path,
                workflow_id=workflow_id,
                event_id=event_id,
                step_id=step_id,
            )
        )
    if step_type in {
        "step.transform.text_list",
        "step.notify.user",
        "step.guard.cooldown",
    }:
        hits.append(
            CoverageHit(
                category=HitCategory.PATTERN,
                item=step_type,
                path=path,
                workflow_id=workflow_id,
                event_id=event_id,
                step_id=step_id,
            )
        )


def _collect_step_hits(
    hits: list[CoverageHit],
    path: Path,
    workflow_id: str | None,
    event_id: str | None,
    step: dict[str, object],
) -> None:
    step_type = _as_str(step.get("type"))
    if step_type is None:
        return
    step_id = _as_str(step.get("id"))
    hits.append(
        CoverageHit(
            category=HitCategory.STEP,
            item=step_type,
            path=path,
            workflow_id=workflow_id,
            event_id=event_id,
            step_id=step_id,
        )
    )

    params = _as_object(step.get("params")) or {}
    if step_type == "step.ui.show_interaction":
        interaction_kind = _as_str(params.get("interaction_kind"))
        component = _as_str(params.get("component"))
        if interaction_kind is not None and component is not None:
            hits.append(
                CoverageHit(
                    category=HitCategory.UI_PAIR,
                    item=f"{interaction_kind}/{component}",
                    path=path,
                    workflow_id=workflow_id,
                    event_id=event_id,
                    step_id=step_id,
                )
            )

    _add_pattern_hits(hits, path, workflow_id, event_id, step_id, step_type, params)


def _collect_workflow_hits(hits: list[CoverageHit], path: Path, workflow: dict[str, object]) -> None:
    workflow_id = _as_str(workflow.get("id"))
    for event in _as_list(workflow.get("events")):
        event_object = _as_object(event)
        if event_object is None:
            continue
        event_id = _as_str(event_object.get("id"))
        trigger = _as_str(event_object.get("trigger"))
        if trigger is not None:
            hits.append(
                CoverageHit(
                    category=HitCategory.TRIGGER,
                    item=trigger,
                    path=path,
                    workflow_id=workflow_id,
                    event_id=event_id,
                )
            )
        for step in _as_list(event_object.get("steps")):
            step_object = _as_object(step)
            if step_object is not None:
                _collect_step_hits(hits, path, workflow_id, event_id, step_object)


def collect_coverage(files: Sequence[Path]) -> CoverageReport:
    hits: list[CoverageHit] = []
    read_issues: list[CoverageIssue] = []
    for path in files:
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            read_issues.append(_read_issue(path, f"invalid JSON ({error})"))
            continue
        except OSError as error:
            read_issues.append(_read_issue(path, f"read failed ({error})"))
            continue

        workflows = _iter_workflow_objects(raw)
        if workflows is None:
            read_issues.append(_read_issue(path, "root must be object or array of objects"))
            continue
        for workflow in workflows:
            _collect_workflow_hits(hits, path, workflow)
    return CoverageReport(files=list(files), hits=hits, read_issues=read_issues)


def _required_code(category: CoverageCategory) -> IssueCode:
    if category == CoverageCategory.TRIGGER:
        return IssueCode.MISSING_REQUIRED_TRIGGER
    if category == CoverageCategory.STEP:
        return IssueCode.MISSING_REQUIRED_STEP
    return IssueCode.MISSING_REQUIRED_UI_PAIR


def evaluate_coverage(
    report: CoverageReport,
    policy: CoveragePolicy,
    *,
    fail_on_warning: bool = False,
) -> list[CoverageIssue]:
    del fail_on_warning
    covered = {(str(hit.category), hit.item) for hit in report.hits if hit.category != HitCategory.PATTERN}
    issues = list(report.read_issues)
    for item in policy.items:
        if item.status == CoverageStatus.EXCLUDED or (str(item.category), item.name) in covered:
            continue
        if item.status == CoverageStatus.REQUIRED:
            issues.append(
                CoverageIssue(
                    code=_required_code(item.category),
                    severity=IssueSeverity.ERROR,
                    category=item.category,
                    item=item.name,
                    message=f"required workflow sample coverage is missing for {item.name}",
                )
            )
            continue
        issues.append(
            CoverageIssue(
                code=IssueCode.MISSING_RECOMMENDED,
                severity=IssueSeverity.WARNING,
                category=item.category,
                item=item.name,
                message=f"recommended workflow sample coverage is missing for {item.name}",
            )
        )
    return issues


def format_issues(issues: list[CoverageIssue], output_format: str) -> str:
    if output_format == FORMAT_LINE:
        return "\n".join(issue.to_line() for issue in issues)
    has_error = any(issue.severity == "ERROR" for issue in issues)
    heading = "Workflow sample coverage check failed:" if has_error else "Workflow sample coverage check warnings:"
    lines = [heading]
    lines.extend(f"- {issue.to_human()}" for issue in issues)
    return "\n".join(lines)
