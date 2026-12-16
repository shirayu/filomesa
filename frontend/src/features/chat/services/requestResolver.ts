import { toJsonObject } from "@/features/chat/automation/events.payload";
import type { NotifyUserDescriptor } from "@/features/chat/automation/executor.notify";
import type { AutomationGuardStore } from "@/features/chat/automation/guards";
import type {
  DiagnosticStepTrace,
  RequestMessagesMode,
  RequestMessagesMutationStartIndex,
} from "@/features/chat/automation/runtime";
import type { BeforeStreamStartTriggerEvent, WorkflowDefinition } from "@/features/chat/automation/types";
import type {
  ChatPromptConfig,
  GenerationContextSelection,
  ModelCapabilities,
  ProviderRequestOptions,
} from "@/types/api/types.gen";
import type { ChatParams, Message } from "@/types/chat";
import type { WorkflowId } from "@/types/semantic-types.gen";
import {
  buildBeforeStreamStartDebugEntry,
  type WorkflowActivityLogEntry,
} from "../hooks/useChatStreaming.workflowDebugEntry";
import { isReasoningEffortSupported } from "../parameters/reasoningEffortCapabilities";
import { buildRequestMessages, resolveContextSelection } from "./requestMessages";

export type { RequestMessagesMode } from "@/features/chat/automation/runtime";

export interface ResolveStreamPayloadInput {
  chatParams: ChatParams;
  chatPromptConfig?: ChatPromptConfig | null;
  modelCapabilities?: ModelCapabilities;
  requestMessages: Message[];
  requestBuilder: {
    historyMessages: Message[];
    latestMessage: Message;
    providerOnlyTrailingMessages?: Message[];
  };
  automationWorkflows?: readonly WorkflowDefinition[];
  guardStore?: AutomationGuardStore;
  onWorkflowDebug?: (entry: WorkflowActivityLogEntry) => void;
  onNotification?: (notification: NotifyUserDescriptor) => void;
}

export interface ResolvedStreamPayload {
  effectiveChatParams: ChatParams;
  effectiveChatPromptConfig: ChatPromptConfig | null;
  providerRequestOptions: ProviderRequestOptions | null;
  effectiveRequestMessages: Message[];
  contextSelection: GenerationContextSelection;
  /** Explicit request-message mutation mode from the automation run. */
  requestMessagesMode: RequestMessagesMode;
  /** Workflow-produced messages only, excluding rebuilt original messages. */
  automationRequestMessagesDelta: Message[];
  /** Explicit index of the first workflow-owned message in the automation result. */
  requestMessagesMutationStartIndex: RequestMessagesMutationStartIndex;
  titleOverride: string | null;
}

const applyReasoningCapabilityGate = (params: ChatParams, capabilities: ModelCapabilities | undefined): ChatParams => {
  if (
    capabilities?.reasoning === "supported" &&
    isReasoningEffortSupported(params.reasoning_effort, capabilities.reasoning_efforts)
  ) {
    return params;
  }
  const { reasoning_effort: _reasoningEffort, ...paramsWithoutReasoning } = params;
  return paramsWithoutReasoning;
};

const withChatParams = (
  event: BeforeStreamStartTriggerEvent,
  chatParams: ChatParams,
): BeforeStreamStartTriggerEvent => ({
  ...event,
  event: {
    ...event.event,
    chat: {
      ...event.event.chat,
      chat_params: toJsonObject(chatParams),
    },
  },
});

interface AutomationRunOutcome {
  effectiveChatParams: ChatParams;
  effectiveChatPromptConfig: ChatPromptConfig | null;
  providerRequestOptions: ProviderRequestOptions | null;
  automationRequestMessages: Message[] | null;
  requestMessagesMode: RequestMessagesMode;
  requestMessagesMutationStartIndex: RequestMessagesMutationStartIndex;
  selectedWorkflowIds: WorkflowId[];
  trace: DiagnosticStepTrace[];
  titleOverride: string | null;
}

const runBeforeStreamStartAutomation = async (
  input: ResolveStreamPayloadInput,
  beforeStreamStartEvent: BeforeStreamStartTriggerEvent,
): Promise<AutomationRunOutcome> => {
  const empty: AutomationRunOutcome = {
    effectiveChatParams: input.chatParams,
    effectiveChatPromptConfig: input.chatPromptConfig ?? null,
    providerRequestOptions: null,
    automationRequestMessages: null,
    requestMessagesMode: "unchanged",
    requestMessagesMutationStartIndex: null,
    selectedWorkflowIds: [],
    trace: [],
    titleOverride: null,
  };
  if (!input.automationWorkflows || input.automationWorkflows.length === 0) {
    return empty;
  }

  const { applyBeforeStreamStartAutomation, WorkflowFailError } = await import("@/features/chat/automation/runtime");
  try {
    const automationResult = await applyBeforeStreamStartAutomation({
      event: beforeStreamStartEvent,
      workflows: input.automationWorkflows,
      guardStore: input.guardStore,
    });
    automationResult.notifications.forEach((notification) => {
      input.onNotification?.(notification);
    });
    return {
      effectiveChatParams: automationResult.chatParams,
      effectiveChatPromptConfig: automationResult.chatPromptConfig,
      providerRequestOptions: automationResult.providerRequestOptions,
      automationRequestMessages: automationResult.requestMessages,
      requestMessagesMode: automationResult.requestMessagesMode,
      requestMessagesMutationStartIndex: automationResult.requestMessagesMutationStartIndex,
      selectedWorkflowIds: automationResult.selectedWorkflowIds,
      trace: automationResult.debugTrace,
      titleOverride: automationResult.titleOverride,
    };
  } catch (error) {
    if (error instanceof WorkflowFailError) {
      input.onWorkflowDebug?.(
        buildBeforeStreamStartDebugEntry(
          beforeStreamStartEvent,
          error.selectedWorkflowIds,
          error.debugTrace,
          empty.effectiveChatParams,
          empty.effectiveChatPromptConfig,
          input.requestMessages,
        ),
      );
    }
    throw error;
  }
};

export const resolveStreamPayload = async (
  input: ResolveStreamPayloadInput,
  beforeStreamStartEvent: BeforeStreamStartTriggerEvent,
): Promise<ResolvedStreamPayload> => {
  const {
    effectiveChatParams: automatedChatParams,
    effectiveChatPromptConfig,
    providerRequestOptions,
    automationRequestMessages,
    requestMessagesMode,
    requestMessagesMutationStartIndex,
    titleOverride,
    selectedWorkflowIds,
    trace,
  } = await runBeforeStreamStartAutomation(input, withChatParams(beforeStreamStartEvent, input.chatParams));

  const effectiveChatParams = applyReasoningCapabilityGate(automatedChatParams, input.modelCapabilities);
  const effectiveRequestBuilderPromptConfig =
    input.requestBuilder.providerOnlyTrailingMessages &&
    effectiveChatPromptConfig?.manual_prompt_template?.before_assistant
      ? {
          ...effectiveChatPromptConfig,
          manual_prompt_template: {
            ...effectiveChatPromptConfig.manual_prompt_template,
            before_assistant: undefined,
          },
        }
      : effectiveChatPromptConfig;

  const rebuiltRequestMessages = [
    ...buildRequestMessages(
      input.requestBuilder.historyMessages,
      input.requestBuilder.latestMessage,
      effectiveRequestBuilderPromptConfig,
    ),
    ...(input.requestBuilder.providerOnlyTrailingMessages ?? []),
  ];

  const automationRequestMessagesDelta: Message[] =
    requestMessagesMutationStartIndex !== null && automationRequestMessages ? automationRequestMessages : [];
  const effectiveRequestMessages =
    requestMessagesMode === "replace"
      ? automationRequestMessagesDelta
      : [...rebuiltRequestMessages, ...automationRequestMessagesDelta];
  const { contextSelection: requestedContextSelection, historyMessages: selectedHistoryMessages } =
    resolveContextSelection(input.requestBuilder.historyMessages, effectiveChatPromptConfig);
  const effectiveMessageIds = new Set(effectiveRequestMessages.map((message) => message.id));
  const contextSelection: GenerationContextSelection = {
    ...requestedContextSelection,
    message_ids: requestedContextSelection.message_ids.filter((id) => effectiveMessageIds.has(id)),
    selected_message_count: selectedHistoryMessages.filter((message) => effectiveMessageIds.has(message.id)).length,
  };

  input.onWorkflowDebug?.(
    buildBeforeStreamStartDebugEntry(
      beforeStreamStartEvent,
      selectedWorkflowIds,
      trace,
      effectiveChatParams,
      effectiveChatPromptConfig,
      effectiveRequestMessages,
    ),
  );

  return {
    effectiveChatParams,
    effectiveChatPromptConfig,
    providerRequestOptions,
    effectiveRequestMessages,
    contextSelection,
    requestMessagesMode,
    automationRequestMessagesDelta,
    requestMessagesMutationStartIndex,
    titleOverride,
  };
};
