"""Coverage policy for workflow sample contract examples."""

from __future__ import annotations

from filomesa.domain.value_objects.workflow_definition_models import WorkflowStepType, WorkflowTriggerType
from scripts.lint.py.contracts.check_workflow_definitions_steps import VALID_INTERACTION_PAIRS
from scripts.lint.py.contracts.check_workflow_sample_coverage_core import (
    CoverageCategory,
    CoverageIssue,
    CoverageItem,
    CoveragePolicy,
    CoverageStatus,
    IssueCode,
    IssueSeverity,
)

_REQUIRED = CoverageStatus.REQUIRED


def _item(category: CoverageCategory, name: str, reason: str | None = None) -> CoverageItem:
    return CoverageItem(category=category, name=name, status=_REQUIRED, reason=reason)


DEFAULT_POLICY = CoveragePolicy(
    items=[
        _item(CoverageCategory.TRIGGER, "trigger.chat.before_stream_start"),
        _item(CoverageCategory.TRIGGER, "trigger.chat.user_message_submitted"),
        _item(
            CoverageCategory.TRIGGER,
            "trigger.chat.stream_chunk_received",
            "High-frequency trigger samples require careful guards.",
        ),
        _item(CoverageCategory.TRIGGER, "trigger.chat.stream_finished"),
        _item(CoverageCategory.TRIGGER, "trigger.chat.session_opened"),
        _item(CoverageCategory.TRIGGER, "trigger.chat.workflow_ui_action"),
        _item(CoverageCategory.STEP, "step.set.chat_params"),
        _item(CoverageCategory.STEP, "step.set.chat_prompt_config"),
        _item(CoverageCategory.STEP, "step.set.system"),
        _item(CoverageCategory.STEP, "step.set.provider_options"),
        _item(CoverageCategory.STEP, "step.set.title_override"),
        _item(CoverageCategory.STEP, "step.append.request_message"),
        _item(
            CoverageCategory.STEP,
            "step.set.request_context",
            "Powerful request replacement samples should be introduced carefully.",
        ),
        _item(CoverageCategory.STEP, "step.control.pause_generation"),
        _item(CoverageCategory.STEP, "step.control.resume_generation"),
        _item(CoverageCategory.STEP, "step.control.stop_workflow"),
        _item(CoverageCategory.STEP, "step.run.llm_task"),
        _item(
            CoverageCategory.STEP,
            "step.set.var",
            "Mostly used for intermediate values and can often be substituted.",
        ),
        _item(CoverageCategory.STEP, "step.transform.text"),
        _item(CoverageCategory.STEP, "step.transform.text_list"),
        _item(CoverageCategory.STEP, "step.extract.json_path"),
        _item(CoverageCategory.STEP, "step.guard.max_runs"),
        _item(CoverageCategory.STEP, "step.guard.cooldown"),
        _item(CoverageCategory.STEP, "step.notify.user"),
        _item(CoverageCategory.STEP, "step.ui.show_interaction"),
        _item(CoverageCategory.STEP, "step.ui.set_compose_input"),
        _item(CoverageCategory.UI_PAIR, "action/button"),
        _item(CoverageCategory.UI_PAIR, "display/notice"),
        _item(CoverageCategory.UI_PAIR, "confirmation/button"),
        _item(CoverageCategory.UI_PAIR, "selection/button_group"),
        _item(CoverageCategory.UI_PAIR, "input/text_input"),
    ]
)


def _expected_policy_keys() -> set[tuple[str, str]]:
    trigger_keys = {(CoverageCategory.TRIGGER.value, item.value) for item in WorkflowTriggerType}
    step_keys = {(CoverageCategory.STEP.value, item.value) for item in WorkflowStepType}
    ui_pair_keys = {
        (CoverageCategory.UI_PAIR.value, f"{kind}/{component}") for kind, component in VALID_INTERACTION_PAIRS
    }
    return trigger_keys | step_keys | ui_pair_keys


def _policy_keys(policy: CoveragePolicy) -> set[tuple[str, str]]:
    return {(str(item.category), item.name) for item in policy.items}


def _policy_issue(item: tuple[str, str], message: str) -> CoverageIssue:
    category, name = item
    return CoverageIssue(
        code=IssueCode.POLICY_MISMATCH,
        severity=IssueSeverity.ERROR,
        category=category,
        item=name,
        message=message,
    )


def validate_policy_contract_sync(policy: CoveragePolicy) -> list[CoverageIssue]:
    expected = _expected_policy_keys()
    actual = _policy_keys(policy)
    issues = [
        _policy_issue(item, f"coverage policy is missing contract item {item[1]}") for item in sorted(expected - actual)
    ]
    issues.extend(
        _policy_issue(item, f"coverage policy includes unsupported contract item {item[1]}")
        for item in sorted(actual - expected)
    )
    return issues
