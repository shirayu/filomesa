import type { WorkflowActivityLogEntry } from "@/features/chat/activityLog/types";
import {
  buildUserMessageSubmittedTriggerEvent,
  type UserMessageSubmittedSourceInput,
} from "@/features/chat/automation/events";
import type { NotifyUserDescriptor } from "@/features/chat/automation/executor.notify";
import { applyUserMessageSubmittedAutomation, WorkflowFailError } from "@/features/chat/automation/runtime";
import type { WorkflowDefinition } from "@/features/chat/automation/types";
import {
  buildWorkflowDebugEntry,
  toDebugJsonObject,
  workflowFailErrorToOperationError,
} from "@/features/chat/hooks/useChatStreaming.workflowDebugEntry";
import { MESSAGE_ROLE } from "@/types/api/contracts.gen";
import type { ChatPromptConfig } from "@/types/api/types.gen";
import type { ChatParams, Message } from "@/types/chat";
import type { OperationError } from "@/types/errors";
import type { SessionId, WireModelId, WorkflowId } from "@/types/semantic-types.gen";

const buildUserMessageSubmittedDebugEntry = (
  event: ReturnType<typeof buildUserMessageSubmittedTriggerEvent>,
  selectedWorkflowIds: WorkflowId[],
  trace: WorkflowActivityLogEntry["trace"],
): WorkflowActivityLogEntry =>
  buildWorkflowDebugEntry({
    trigger: event.trigger,
    event: event.event,
    selectedWorkflowIds,
    trace,
    beforeContext: event.event,
    afterContext: event.event,
  });

const toUnexpectedWorkflowOperationError = (
  error: unknown,
  event: ReturnType<typeof buildUserMessageSubmittedTriggerEvent>,
): OperationError => ({
  source: "workflow",
  message: error instanceof Error ? error.message : String(error),
  retryable: false,
  cause: error,
  context: { event: toDebugJsonObject(event.event) },
});

const throwIfAborted = (signal?: AbortSignal): void => {
  if (signal?.aborted) throw signal.reason ?? new Error("Automation execution aborted");
};

export interface TriggerUserMessageSubmittedInput {
  message: Message;
  source: UserMessageSubmittedSourceInput;
  selectedModel: WireModelId | null;
  chatParams: ChatParams;
  chatPromptConfig?: ChatPromptConfig | null;
  automationWorkflows?: readonly WorkflowDefinition[];
  onWorkflowDebug?: (entry: WorkflowActivityLogEntry) => void;
  onNotification?: (notification: NotifyUserDescriptor) => void;
  isTempMode: boolean;
  currentSessionId?: SessionId;
  setError: (error: OperationError | null) => void;
  signal?: AbortSignal;
}
export const triggerUserMessageSubmittedAutomation = async ({
  message,
  source,
  selectedModel,
  chatParams,
  chatPromptConfig,
  automationWorkflows,
  onWorkflowDebug,
  onNotification,
  isTempMode,
  currentSessionId,
  setError,
  signal,
}: TriggerUserMessageSubmittedInput): Promise<void> => {
  if (message.role !== MESSAGE_ROLE.USER || !message.id) {
    return;
  }
  throwIfAborted(signal);

  const event = buildUserMessageSubmittedTriggerEvent({
    sessionId: isTempMode ? null : (currentSessionId ?? null),
    isTempSession: isTempMode,
    selectedModel,
    chatParams,
    chatPromptConfig,
    source,
    message,
  });

  if (!automationWorkflows || automationWorkflows.length === 0) {
    onWorkflowDebug?.(buildUserMessageSubmittedDebugEntry(event, [], []));
    return;
  }

  try {
    const result = await applyUserMessageSubmittedAutomation({
      event,
      workflows: automationWorkflows,
      signal,
    });
    throwIfAborted(signal);
    onWorkflowDebug?.(buildUserMessageSubmittedDebugEntry(event, result.selectedWorkflowIds, result.debugTrace));
    for (const notification of result.notifications) {
      onNotification?.(notification);
    }
  } catch (error) {
    if (signal?.aborted) throw error;
    if (error instanceof WorkflowFailError) {
      onWorkflowDebug?.(buildUserMessageSubmittedDebugEntry(event, error.selectedWorkflowIds, error.debugTrace));
      setError(workflowFailErrorToOperationError(error));
      throw error;
    }
    setError(toUnexpectedWorkflowOperationError(error, event));
    throw error;
  }
};
