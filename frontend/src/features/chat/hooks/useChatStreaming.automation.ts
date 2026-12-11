import { v4 as uuidv4 } from "uuid";
import type { WorkflowActivityLogEntry } from "@/features/chat/activityLog/types";
import { buildBeforeStreamStartTriggerEvent, buildStreamFinishedTriggerEvent } from "@/features/chat/automation/events";
import { buildStreamFinishedTelemetry } from "@/features/chat/automation/events.payload";
import type { NotifyUserDescriptor } from "@/features/chat/automation/executor.notify";
import type { AutomationGuardStore } from "@/features/chat/automation/guards";
import { WorkflowFailError } from "@/features/chat/automation/runtime";
import type {
  AutomationStreamController,
  AutomationStreamControlStore,
} from "@/features/chat/automation/streamControl";
import {
  createStreamAutomationRuntime,
  type StreamAutomationRuntime,
  type StreamDispatchResult,
} from "@/features/chat/automation/streamRuntime";
import type { BeforeStreamStartTriggerEvent, WorkflowDefinition } from "@/features/chat/automation/types";
import type { ExistingSessionPersistenceEvidence } from "@/features/chat/persistence/evidence";
import type { FinishReason, PersistedMutationEvidenceByStep } from "@/types/api/contracts.gen";
import type { ChatPromptConfig } from "@/types/api/types.gen";
import type { ChatParams, Message } from "@/types/chat";
import type { MessageId, WireModelId } from "@/types/semantic-types.gen";
import { trustedWorkflowRunId } from "@/types/semantic-types.gen";
import {
  BEFORE_STREAM_START_REQUEST_SOURCE_KIND,
  type StreamFinishedStatus,
  WORKFLOW_TRIGGER_TYPE,
} from "@/types/workflow/contracts.gen";
import type { StreamingGenerationData, StreamOptions } from "./useChatStreaming";
import type { PauseState } from "./useChatStreaming.control";
import { createAutomationStreamController } from "./useChatStreaming.control";
import { buildStreamFinishedDebugEntry } from "./useChatStreaming.workflowDebugEntry";

export interface StreamAutomationFlags {
  hasAutomationWorkflows: boolean;
  hasStreamChunkWorkflows: boolean;
  hasStreamFinishedWorkflows: boolean;
}

export interface StreamFinalState {
  finalContent: string;
  finalReasoning: string;
  streamStatus: StreamFinishedStatus;
  streamErrorMessage: string | null;
  assistantMessagePayload: StreamFinishedMessagePayload | null;
  persistenceRequired?: boolean;
  persistenceEvidence?: ExistingSessionPersistenceEvidence;
  persistenceEvidenceByStep?: PersistedMutationEvidenceByStep;
}

export interface StreamFinishedMessagePayload {
  id: MessageId;
  role: "assistant";
  text_content: string;
  parts: Array<Record<string, unknown>>;
}

export const getStreamAutomationFlags = (
  workflows: readonly WorkflowDefinition[] | undefined,
): StreamAutomationFlags => ({
  hasAutomationWorkflows: (workflows?.length ?? 0) > 0,
  hasStreamChunkWorkflows:
    workflows?.some(
      (workflow) =>
        workflow.enabled &&
        workflow.events.some((event) => event.trigger === WORKFLOW_TRIGGER_TYPE.CHAT_STREAM_CHUNK_RECEIVED),
    ) ?? false,
  hasStreamFinishedWorkflows:
    workflows?.some(
      (workflow) =>
        workflow.enabled &&
        workflow.events.some((event) => event.trigger === WORKFLOW_TRIGGER_TYPE.CHAT_STREAM_FINISHED),
    ) ?? false,
});

export const ensureStreamController = (
  streamControllerRef: React.MutableRefObject<AutomationStreamController | null>,
  pauseState: PauseState,
): AutomationStreamController => {
  if (!streamControllerRef.current) {
    streamControllerRef.current = createAutomationStreamController(pauseState);
  }
  return streamControllerRef.current;
};

export const initializeStreamAutomationRuntime = (
  streamAutomationRuntimeRef: React.MutableRefObject<StreamAutomationRuntime | null>,
  options: StreamOptions,
  flags: StreamAutomationFlags,
  streamControlStore: AutomationStreamControlStore,
  guardStore?: AutomationGuardStore,
  onNotification?: (notification: NotifyUserDescriptor) => void,
): void => {
  if (!flags.hasAutomationWorkflows) {
    streamAutomationRuntimeRef.current = null;
    return;
  }
  // lint: closed-contract-boundary-exempt - chatScopeId multiplexes across SessionId and MessageId as a local scope key
  streamAutomationRuntimeRef.current = createStreamAutomationRuntime({
    chatScopeId: options.sessionId ?? options.assistantMessageId,
    runId: trustedWorkflowRunId(uuidv4()),
    workflows: options.automationWorkflows,
    streamControlStore,
    guardStore,
    onNotification,
  });
};

export const createBeforeStreamStartEvent = (options: StreamOptions): BeforeStreamStartTriggerEvent => {
  if (options.selectedModel === null) throw new Error("chat automation event requires conversationModel");
  return buildBeforeStreamStartTriggerEvent({
    ...options,
    conversationModel: options.selectedModel,
    requestSource: options.requestSource ?? {
      kind: BEFORE_STREAM_START_REQUEST_SOURCE_KIND.CHAT_INPUT,
      messageId: null,
      mode: null,
    },
  });
};

export const finalizeStreamAutomationRuntime = async (
  runtimeRef: React.MutableRefObject<StreamAutomationRuntime | null>,
  flags: StreamAutomationFlags,
  options: {
    selectedModel: WireModelId | null;
    chatParams: ChatParams;
    chatPromptConfig: ChatPromptConfig | null;
    assistantMessageId: MessageId;
    regeneratingSourceMessageId?: MessageId | null;
    continuationSourceMessageId?: MessageId | null;
    finishReason: FinishReason | null;
    requestMessages?: Message[];
    onWorkflowDebug?: (entry: WorkflowActivityLogEntry) => void;
    accumulatedData?: StreamingGenerationData;
  },
  finalState: StreamFinalState,
): Promise<StreamDispatchResult> => {
  const runtime = runtimeRef.current;
  if (!runtime) {
    return { interactions: [], composerActions: [], debugTrace: [], selectedWorkflowIds: [] };
  }

  let dispatchResult: StreamDispatchResult = {
    interactions: [],
    composerActions: [],
    debugTrace: [],
    selectedWorkflowIds: [],
  };
  try {
    await runtime.awaitIdle();
    if (flags.hasStreamFinishedWorkflows) {
      const tokensUsed = options.accumulatedData?.generation_result?.token_usage?.total_tokens ?? null;
      const telemetry = buildStreamFinishedTelemetry(
        options.accumulatedData?.generation_telemetry,
        finalState.streamStatus,
        tokensUsed,
      );
      const triggerEvent = buildStreamFinishedTriggerEvent({
        ...options,
        status: finalState.streamStatus,
        accumulatedContent: finalState.finalContent,
        accumulatedReasoning: finalState.finalReasoning,
        finishReason: options.finishReason,
        errorMessage: finalState.streamErrorMessage,
        requestMessages: options.requestMessages,
        message: finalState.assistantMessagePayload,
        telemetry,
      });
      try {
        dispatchResult = await runtime.dispatch(triggerEvent);
        options.onWorkflowDebug?.(
          buildStreamFinishedDebugEntry(triggerEvent, dispatchResult.selectedWorkflowIds, dispatchResult.debugTrace),
        );
      } catch (err) {
        const selectedWorkflowIds = err instanceof WorkflowFailError ? err.selectedWorkflowIds : [];
        const debugTrace = err instanceof WorkflowFailError ? err.debugTrace : [];
        options.onWorkflowDebug?.(buildStreamFinishedDebugEntry(triggerEvent, selectedWorkflowIds, debugTrace));
        throw err;
      }
    }
  } finally {
    runtime.cleanup();
    if (runtimeRef.current === runtime) {
      runtimeRef.current = null;
    }
  }
  return dispatchResult;
};
