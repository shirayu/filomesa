"""Workflow runtime and trace models."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from filomesa.domain.errors.codes import WorkflowControl
from filomesa.domain.value_objects.identifiers import (
    DurationMilliseconds,
    WorkflowId,
    WorkflowRunId,
    WorkflowStepId,
)
from filomesa.domain.value_objects.json_types import JsonObject, JsonValue


class WorkflowRuntimeContext(BaseModel):
    """Runtime context identifying the workflow execution."""

    model_config = ConfigDict(frozen=True)

    id: WorkflowId
    name: str
    run_id: WorkflowRunId
    trigger: str


class RuntimeBudget(BaseModel):
    """Resource budget for a step execution."""

    model_config = ConfigDict(frozen=True)

    now: str
    timeout_ms: DurationMilliseconds
    max_tokens_budget: int
    llm_call_budget: int


class StepPatch(BaseModel):
    """Diff-only patch produced by a step."""

    model_config = ConfigDict(frozen=True)

    vars: JsonObject | None = None
    chat_params: JsonObject | None = None
    chat_prompt_config: JsonObject | None = None
    provider_request_options: JsonObject | None = None
    request_messages: list[JsonObject] | None = None
    title_override: str | None = None


class StepInput(BaseModel):
    """Common input contract for all steps."""

    model_config = ConfigDict(frozen=True)

    workflow: WorkflowRuntimeContext
    event: JsonObject
    vars: JsonObject
    step_result: JsonObject | None
    runtime: RuntimeBudget


class StepOutput(BaseModel):
    """Common output contract for all steps."""

    model_config = ConfigDict(frozen=True)

    patch: StepPatch
    result: JsonValue
    control: WorkflowControl


class StepError(BaseModel):
    """Error contract for a step failure."""

    model_config = ConfigDict(frozen=True)

    code: str
    message: str
    retriable: bool
    details: JsonObject | None = None


class WorkflowStepTraceStatus(StrEnum):
    """Step trace status vocabulary."""

    APPLIED = "applied"
    ERROR_CONTINUE = "error_continue"
    ERROR_STOP_WORKFLOW = "error_stop_workflow"
    ERROR_FAIL = "error_fail"


class WorkflowStepTrace(BaseModel):
    """Debug trace entry for a single step execution."""

    model_config = ConfigDict(frozen=True)

    workflow_id: WorkflowId
    step_id: WorkflowStepId | None = None
    step_type: str
    status: WorkflowStepTraceStatus
    patch: JsonObject | None = None
    error: str | None = None
