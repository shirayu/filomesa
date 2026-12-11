import type { DurationMilliseconds, WorkflowRunId } from "@/types/semantic-types.gen";
import { WORKFLOW_STEP_TRACE_STATUS } from "@/types/workflow/contracts.gen";
import type { NotifyUserDescriptor } from "./executor.notify";
import { createWorkflowStoppedAfterStepFailedNotification } from "./executor.notify";
import { appendErrorTrace } from "./runtime.execution.trace";
import type { DiagnosticStepTrace } from "./runtime.execution.types";
import { isRetriableStepError, RETRY_MAX_ATTEMPTS } from "./runtime.retry";
import type { StepOutput, WorkflowDefinition, WorkflowEventDefinition } from "./types";

const WORKFLOW_TRACE_STATUS = WORKFLOW_STEP_TRACE_STATUS;

export const appendFallbackErrorTrace = ({
  debugTrace,
  workflow,
  workflowEvent,
  step,
  output,
  workflowRunKey,
  notifications,
  attempt,
  duration_ms,
}: {
  debugTrace: DiagnosticStepTrace[];
  workflow: WorkflowDefinition;
  workflowEvent: WorkflowEventDefinition;
  step: WorkflowEventDefinition["steps"][number];
  output: StepOutput;
  workflowRunKey: WorkflowRunId;
  notifications: NotifyUserDescriptor[];
  attempt?: number;
  duration_ms?: DurationMilliseconds;
}): void => {
  if (output.internal?.fallback_error === undefined) return;
  const status =
    output.control === "stop_workflow"
      ? WORKFLOW_TRACE_STATUS.ERROR_STOP_WORKFLOW
      : WORKFLOW_TRACE_STATUS.ERROR_CONTINUE;
  appendErrorTrace({
    debugTrace,
    workflow,
    workflowEvent,
    step,
    status,
    error: output.internal.fallback_error,
    run_id: workflowRunKey,
    retriable: isRetriableStepError(step, output.internal.fallback_error),
    retry_exhausted: attempt !== undefined && attempt >= RETRY_MAX_ATTEMPTS,
    attempt,
    duration_ms,
  });
  if (status === WORKFLOW_TRACE_STATUS.ERROR_STOP_WORKFLOW) {
    notifications.push(createWorkflowStoppedAfterStepFailedNotification());
  }
};
