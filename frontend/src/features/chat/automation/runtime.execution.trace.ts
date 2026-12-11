import type { ErrorCode } from "@/types/errors";
import { type DurationMilliseconds, trustedWorkflowStepId, type WorkflowRunId } from "@/types/semantic-types.gen";
import { WORKFLOW_STEP_TRACE_STATUS } from "@/types/workflow/contracts.gen";
import { AutomationExecutionError } from "./executor.errors";
import type { DiagnosticStepTrace } from "./runtime.execution.types";
import type { JsonObject, WorkflowDefinition, WorkflowEventDefinition } from "./types";

const WORKFLOW_TRACE_STATUS = WORKFLOW_STEP_TRACE_STATUS;

export const getExecutionErrorCode = (error: unknown): ErrorCode | null => {
  if (error instanceof AutomationExecutionError) return error.errorResponse.error_code ?? null;
  return null;
};

export const appendAppliedTrace = ({
  debugTrace,
  workflow,
  workflowEvent,
  step,
  patch,
  run_id,
  attempt,
  duration_ms,
}: {
  debugTrace: DiagnosticStepTrace[];
  workflow: WorkflowDefinition;
  workflowEvent: WorkflowEventDefinition;
  step: WorkflowEventDefinition["steps"][number];
  patch: JsonObject;
  run_id: WorkflowRunId;
  attempt?: number;
  duration_ms?: DurationMilliseconds;
}): void => {
  debugTrace.push({
    workflow_id: workflow.id,
    step_id: step.id ? trustedWorkflowStepId(step.id) : null,
    step_type: step.type,
    status: WORKFLOW_TRACE_STATUS.APPLIED,
    patch,
    run_id,
    trigger: workflowEvent.trigger,
    // lint: primitive-type-exempt - workflow-execution-history correlation identifier
    event_id: workflowEvent.id,
    retriable: false,
    ...(attempt !== undefined ? { attempt } : {}),
    ...(duration_ms !== undefined ? { duration_ms } : {}),
  });
};

export const appendErrorTrace = ({
  debugTrace,
  workflow,
  workflowEvent,
  step,
  status,
  error,
  run_id,
  retriable = false,
  attempt,
  duration_ms,
  retry_scheduled,
  retry_exhausted,
}: {
  debugTrace: DiagnosticStepTrace[];
  workflow: WorkflowDefinition;
  workflowEvent: WorkflowEventDefinition;
  step: WorkflowEventDefinition["steps"][number];
  status:
    | typeof WORKFLOW_TRACE_STATUS.ERROR_CONTINUE
    | typeof WORKFLOW_TRACE_STATUS.ERROR_STOP_WORKFLOW
    | typeof WORKFLOW_TRACE_STATUS.ERROR_FAIL;
  error: unknown;
  run_id: WorkflowRunId;
  retriable?: boolean;
  attempt?: number;
  duration_ms?: DurationMilliseconds;
  retry_scheduled?: boolean;
  retry_exhausted?: boolean;
}): void => {
  const errorMessage = error instanceof Error ? error.message : "unknown automation step error";
  debugTrace.push({
    workflow_id: workflow.id,
    step_id: step.id ? trustedWorkflowStepId(step.id) : null,
    step_type: step.type,
    status,
    error: errorMessage,
    run_id,
    trigger: workflowEvent.trigger,
    // lint: primitive-type-exempt - workflow-execution-history correlation identifier
    event_id: workflowEvent.id,
    error_code: getExecutionErrorCode(error),
    retriable,
    ...(attempt !== undefined ? { attempt } : {}),
    ...(duration_ms !== undefined ? { duration_ms } : {}),
    ...(retry_scheduled !== undefined ? { retry_scheduled } : {}),
    ...(retry_exhausted !== undefined ? { retry_exhausted } : {}),
  });
};
