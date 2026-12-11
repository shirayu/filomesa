import { PROVIDER_REQUEST_PATCH_MODE } from "@/types/api/contracts.gen";
import {
  trustedWorkflowStepId,
  type WorkflowId,
  type WorkflowRunId,
  type WorkflowStepId,
} from "@/types/semantic-types.gen";
import { WORKFLOW_STEP_TRACE_STATUS } from "@/types/workflow/contracts.gen";
import { applyStepPatch } from "./executor";
import type { StepExecutionContext } from "./executor.control";
import { createWorkflowStoppedAfterStepFailedNotification, type NotifyUserDescriptor } from "./executor.notify";
import type { RequestMessagesMode, RequestMessagesMutationStartIndex } from "./runtime.execution";
import { appendAppliedTrace, appendErrorTrace } from "./runtime.execution.trace";
import type { DiagnosticStepTrace } from "./runtime.execution.types";
import { appendFallbackErrorTrace } from "./runtime.fallbackTrace";
import { executeStepWithRetry, type StepAttemptFailure } from "./runtime.retry";
import type {
  ComposerAction,
  InteractionDefinition,
  StepControl,
  StepInput,
  WorkflowDefinition,
  WorkflowEventDefinition,
} from "./types";

const WORKFLOW_TRACE_STATUS = WORKFLOW_STEP_TRACE_STATUS;

const collectNotification = (output: { notification?: NotifyUserDescriptor }, dest: NotifyUserDescriptor[]): void => {
  if (output.notification) dest.push(output.notification);
};

const createStepFailureError = (workflowId: WorkflowId, stepId: WorkflowStepId | undefined, error: unknown): Error => {
  const suffix = stepId ? ` (step: ${stepId})` : "";
  const message = error instanceof Error ? error.message : "unknown automation step error";
  return new Error(`workflow '${workflowId}' failed${suffix}: ${message}`);
};

export const createStepErrorHandler = ({
  workflow,
  workflowEvent,
  errorControl,
  run_id,
  debugTrace,
  notifications,
}: {
  workflow: WorkflowDefinition;
  workflowEvent: WorkflowEventDefinition;
  errorControl: StepControl;
  run_id: WorkflowRunId;
  debugTrace: DiagnosticStepTrace[];
  notifications: NotifyUserDescriptor[];
}) => {
  return (step: WorkflowEventDefinition["steps"][number], failure: StepAttemptFailure): "continue" | "break" => {
    const { error, attempt, duration_ms, retriable, retry_exhausted } = failure;
    const traceBase = {
      debugTrace,
      workflow,
      workflowEvent,
      step,
      error,
      run_id,
      retriable,
      retry_exhausted,
      attempt,
      duration_ms,
    };
    if (errorControl === "continue") {
      appendErrorTrace({ ...traceBase, status: WORKFLOW_TRACE_STATUS.ERROR_CONTINUE });
      return "continue";
    }
    if (errorControl === "stop_workflow") {
      appendErrorTrace({ ...traceBase, status: WORKFLOW_TRACE_STATUS.ERROR_STOP_WORKFLOW });
      notifications.push(createWorkflowStoppedAfterStepFailedNotification());
      return "break";
    }
    appendErrorTrace({ ...traceBase, status: WORKFLOW_TRACE_STATUS.ERROR_FAIL });
    throw createStepFailureError(workflow.id, step.id ? trustedWorkflowStepId(step.id) : undefined, error);
  };
};

export interface StepRunState {
  current: StepInput;
  requestMessagesMode: RequestMessagesMode;
  requestMessagesMutationStartIndex: RequestMessagesMutationStartIndex;
  interactions: InteractionDefinition[];
  composerActions: ComposerAction[];
  notifications: NotifyUserDescriptor[];
}

export const runWorkflowStep = async ({
  step,
  workflow,
  workflowEvent,
  stepExecutionContext,
  debugTrace,
  run_id,
  state,
}: {
  step: WorkflowEventDefinition["steps"][number];
  workflow: WorkflowDefinition;
  workflowEvent: WorkflowEventDefinition;
  stepExecutionContext: StepExecutionContext;
  debugTrace: DiagnosticStepTrace[];
  run_id: WorkflowRunId;
  state: StepRunState;
}): Promise<"continue" | "stop_workflow"> => {
  const { output, attempt, duration_ms } = await executeStepWithRetry({
    workflow,
    workflowEvent,
    step,
    current: state.current,
    stepExecutionContext,
    debugTrace,
    workflowRunKey: run_id,
  });
  const traceBase = { debugTrace, workflow, workflowEvent, step, run_id, attempt, duration_ms };
  appendFallbackErrorTrace({ ...traceBase, output, workflowRunKey: run_id, notifications: state.notifications });
  appendAppliedTrace({ ...traceBase, patch: output.patch });
  const currentRequest = state.current.event.request;
  const currentRequestMessageCount =
    currentRequest && typeof currentRequest === "object" && !Array.isArray(currentRequest)
      ? Array.isArray(currentRequest.messages)
        ? currentRequest.messages.length
        : 0
      : 0;
  state.current = applyStepPatch(state.current, output);
  if (output.patch.request_messages) {
    if (output.internal?.request_messages_mode === PROVIDER_REQUEST_PATCH_MODE.REPLACE) {
      state.requestMessagesMode = "replace";
      state.requestMessagesMutationStartIndex = 0;
    } else {
      if (state.requestMessagesMutationStartIndex === null) {
        state.requestMessagesMutationStartIndex = currentRequestMessageCount;
      }
      state.requestMessagesMode = "append";
    }
  }
  if (output.interaction) state.interactions.push(output.interaction);
  if (output.composerAction) state.composerActions.push(output.composerAction);
  collectNotification(output, state.notifications);
  return output.control === "stop_workflow" ? "stop_workflow" : "continue";
};
