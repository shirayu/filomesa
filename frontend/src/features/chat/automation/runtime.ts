import type { WorkflowId } from "@/types/semantic-types.gen";
import type { WorkflowStepTrace } from "@/types/workflow/types.gen";
import { selectEventsForTriggerImpl, selectUiActionEventsForWorkflowImpl } from "./evaluator.selection";
import type { NotifyUserDescriptor } from "./executor.notify";
import { assertJsonObject } from "./executor.shared";
import { WorkflowFailError } from "./runtime.errors";
import {
  createInitialStepInput,
  createWorkflowExecutionStores,
  type DiagnosticStepTrace,
  executeWorkflowEvent,
} from "./runtime.execution";
import type {
  ComposerAction,
  InteractionDefinition,
  SessionOpenedTriggerEvent,
  UserMessageSubmittedTriggerEvent,
  WorkflowDefinition,
  WorkflowUiActionTriggerEvent,
} from "./types";

export { WorkflowFailError } from "./runtime.errors";
export type {
  DiagnosticStepTrace,
  RequestMessagesMode,
  RequestMessagesMutationStartIndex,
} from "./runtime.execution";
export {
  applyBeforeStreamStartAutomation,
  type BeforeStreamStartAutomationInput,
  type BeforeStreamStartAutomationResult,
} from "./runtime.stream";
export type { WorkflowStepTrace };

export interface WorkflowInteractionState {
  workflow_id: WorkflowId;
  interactions: InteractionDefinition[];
}

export interface SessionOpenedAutomationResult {
  selectedWorkflowIds: WorkflowId[];
  debugTrace: DiagnosticStepTrace[];
  interactions: WorkflowInteractionState[];
  notifications: NotifyUserDescriptor[];
}

export interface UserMessageSubmittedAutomationResult {
  selectedWorkflowIds: WorkflowId[];
  debugTrace: DiagnosticStepTrace[];
  notifications: NotifyUserDescriptor[];
}

export interface WorkflowUiActionAutomationResult {
  selectedWorkflowIds: WorkflowId[];
  debugTrace: DiagnosticStepTrace[];
  targetWorkflowId: WorkflowId;
  interactions: InteractionDefinition[];
  composerActions: ComposerAction[];
  notifications: NotifyUserDescriptor[];
}

export const applySessionOpenedAutomation = async ({
  event,
  workflows = [],
}: {
  event: SessionOpenedTriggerEvent;
  workflows?: readonly WorkflowDefinition[];
}): Promise<SessionOpenedAutomationResult> => {
  const context = { event: assertJsonObject(event.event, "event"), vars: {}, step_result: null };
  const selected = selectEventsForTriggerImpl({ workflows, trigger: event.trigger, context });

  const debugTrace: DiagnosticStepTrace[] = [];
  const interactions: WorkflowInteractionState[] = [];
  const notifications: NotifyUserDescriptor[] = [];
  const selectedWorkflowIds = [...new Set(selected.map((s) => s.workflow.id))];
  const current = createInitialStepInput(event);
  const stores = createWorkflowExecutionStores();

  for (const { workflow, event: workflowEvent } of selected) {
    try {
      const result = await executeWorkflowEvent(workflow, workflowEvent, current, debugTrace, stores);
      interactions.push({ workflow_id: workflow.id, interactions: result.interactions });
      notifications.push(...result.notifications);
    } catch (error) {
      throw new WorkflowFailError(
        error instanceof Error ? error.message : "workflow failed",
        selectedWorkflowIds,
        debugTrace,
      );
    }
  }

  return { selectedWorkflowIds, debugTrace, interactions, notifications };
};

export const applyUserMessageSubmittedAutomation = async ({
  event,
  workflows = [],
  signal,
}: {
  event: UserMessageSubmittedTriggerEvent;
  workflows?: readonly WorkflowDefinition[];
  signal?: AbortSignal;
}): Promise<UserMessageSubmittedAutomationResult> => {
  const context = { event: assertJsonObject(event.event, "event"), vars: {}, step_result: null };
  const selected = selectEventsForTriggerImpl({ workflows, trigger: event.trigger, context });

  const debugTrace: DiagnosticStepTrace[] = [];
  const notifications: NotifyUserDescriptor[] = [];
  const selectedWorkflowIds = [...new Set(selected.map((s) => s.workflow.id))];
  const current = createInitialStepInput(event);
  const stores = createWorkflowExecutionStores();

  for (const { workflow, event: workflowEvent } of selected) {
    if (signal?.aborted) throw signal.reason ?? new Error("Automation execution aborted");
    try {
      const result = await executeWorkflowEvent(
        workflow,
        workflowEvent,
        current,
        debugTrace,
        stores,
        "unchanged",
        null,
        signal,
      );
      notifications.push(...result.notifications);
    } catch (error) {
      if (signal?.aborted) throw error;
      throw new WorkflowFailError(
        error instanceof Error ? error.message : "workflow failed",
        selectedWorkflowIds,
        debugTrace,
      );
    }
  }

  return { selectedWorkflowIds, debugTrace, notifications };
};

export const applyWorkflowUiActionAutomation = async ({
  event,
  workflows = [],
}: {
  event: WorkflowUiActionTriggerEvent;
  workflows?: readonly WorkflowDefinition[];
}): Promise<WorkflowUiActionAutomationResult> => {
  const targetWorkflowId = event.event.interaction.workflow_id;
  const targetWorkflow = workflows.find((w) => w.id === targetWorkflowId && w.enabled);
  const debugTrace: DiagnosticStepTrace[] = [];

  if (!targetWorkflow) {
    return {
      selectedWorkflowIds: [],
      debugTrace,
      targetWorkflowId,
      interactions: [],
      composerActions: [],
      notifications: [],
    };
  }

  const context = { event: assertJsonObject(event.event, "event"), vars: {}, step_result: null };
  const matchingEvents = selectUiActionEventsForWorkflowImpl(targetWorkflow, context);
  const selectedWorkflowIds = matchingEvents.length > 0 ? [targetWorkflowId] : [];

  if (matchingEvents.length === 0) {
    return {
      selectedWorkflowIds,
      debugTrace,
      targetWorkflowId,
      interactions: [],
      composerActions: [],
      notifications: [],
    };
  }
  if (matchingEvents.length > 1) {
    throw new WorkflowFailError(
      `Ambiguous workflow_ui_action handlers for workflow ${targetWorkflowId}`,
      selectedWorkflowIds,
      debugTrace,
    );
  }

  const workflowEvent = matchingEvents[0];
  try {
    const result = await executeWorkflowEvent(
      targetWorkflow,
      workflowEvent,
      createInitialStepInput(event),
      debugTrace,
      createWorkflowExecutionStores(),
    );
    return {
      selectedWorkflowIds,
      debugTrace,
      targetWorkflowId,
      interactions: result.interactions,
      composerActions: result.composerActions,
      notifications: result.notifications,
    };
  } catch (error) {
    throw new WorkflowFailError(
      error instanceof Error ? error.message : "workflow failed",
      selectedWorkflowIds,
      debugTrace,
    );
  }
};
