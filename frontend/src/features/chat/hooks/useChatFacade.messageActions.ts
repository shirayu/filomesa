import type { QueryClient } from "@tanstack/react-query";
import { useCallback } from "react";
import type { WorkflowActivityLogEntry } from "@/features/chat/activityLog/types";
import type { UserMessageSubmittedSourceInput } from "@/features/chat/automation/events";
import type { NotifyUserDescriptor } from "@/features/chat/automation/executor.notify";
import type { WorkflowDefinition } from "@/features/chat/automation/types";
import { triggerChatHistoryReconciliation } from "@/features/chat/sessions/chatHistoryReconciliationTrigger";
import { chatSessionService } from "@/features/chat/sessions/chatSessionService";
import { createChatBoundaryKeyForSessionState } from "@/features/chat/shared/chatBoundaryKey";
import type { ChatPromptConfig } from "@/types/api/types.gen";
import type { ChatParams, Message } from "@/types/chat";
import type { SessionId, WireModelId } from "@/types/semantic-types.gen";
import { WORKFLOW_TRIGGER_TYPE } from "@/types/workflow/contracts.gen";
import { buildRequestMessages } from "../services/requestMessages";
import type { useExecuteAssistantStream } from "./useChatFacade.executeAssistantStream";
import { useChatFacadeSendMessage } from "./useChatFacade.sendMessageAction";
import type { UseChatFacadeOptions } from "./useChatFacade.types";
import { triggerUserMessageSubmittedAutomation } from "./useChatFacade.userMessageSubmitted";
import { useChatMessageActions } from "./useChatMessageActions";
import type { useChatState } from "./useChatState";

type ChatFacadeState = ReturnType<typeof useChatState>;
type ExecuteAssistantStream = ReturnType<typeof useExecuteAssistantStream>;

type UseChatFacadeMessageActionsOptions = {
  state: ChatFacadeState;
  isTempMode: boolean;
  currentSessionId?: SessionId;
  selectedModel: WireModelId | null;
  chatParams: ChatParams;
  chatPromptConfig?: ChatPromptConfig | null;
  automationWorkflows?: readonly WorkflowDefinition[];
  onWorkflowDebug?: (entry: WorkflowActivityLogEntry) => void;
  onNotification?: (notification: NotifyUserDescriptor) => void;
  onSessionSaved?: UseChatFacadeOptions["onSessionSaved"];
  getCurrentBoundaryKey: () => ReturnType<typeof createChatBoundaryKeyForSessionState>;
  executeAssistantStream: ExecuteAssistantStream;
  queryClient: QueryClient;
  onGenerationPendingChange: (pending: boolean) => void;
};

/** Wires chat message operations, submission automation, and send preparation for the facade. */
export const useChatFacadeMessageActions = ({
  state,
  isTempMode,
  currentSessionId,
  selectedModel,
  chatParams,
  chatPromptConfig,
  automationWorkflows,
  onWorkflowDebug,
  onNotification,
  onSessionSaved,
  getCurrentBoundaryKey,
  executeAssistantStream,
  queryClient,
  onGenerationPendingChange,
}: UseChatFacadeMessageActionsOptions) => {
  const {
    activeBranchMessages,
    isLoading,
    addMessage,
    clearAssistantEditContinuationProjection,
    updateMessageId,
    applyCanonicalMessage,
    setActiveMessageId,
    setResendingMessageId,
    setMessageOperationState,
    removeMessage,
    chatTree,
    activeMessageId,
    setError,
  } = state;
  const hasUserMessageSubmittedAutomation =
    automationWorkflows?.some(
      (workflow) =>
        workflow.enabled &&
        workflow.events.some((event) => event.trigger === WORKFLOW_TRIGGER_TYPE.CHAT_USER_MESSAGE_SUBMITTED),
    ) ?? false;

  const triggerUserMessageSubmitted = useCallback(
    async (message: Message, source: UserMessageSubmittedSourceInput, signal?: AbortSignal) => {
      const boundaryKey = createChatBoundaryKeyForSessionState({ isTempMode, currentSessionId });
      await triggerUserMessageSubmittedAutomation({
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
        setError: (nextError) => {
          if (signal?.aborted || getCurrentBoundaryKey() !== boundaryKey) return;
          setError(nextError);
        },
        signal,
      });
    },
    [
      automationWorkflows,
      chatParams,
      chatPromptConfig,
      currentSessionId,
      getCurrentBoundaryKey,
      isTempMode,
      onNotification,
      onWorkflowDebug,
      selectedModel,
      setError,
    ],
  );

  const messageActions = useChatMessageActions(
    {
      addMessage,
      removeMessage,
      clearAssistantEditContinuationProjection,
      updateMessageId,
      applyCanonicalMessage,
      setActiveMessageId,
      setResendingMessageId,
      setMessageOperationState,
    },
    {
      chatTree,
      messages: activeBranchMessages,
      activeMessageId,
      isLoading,
      isTempMode,
      hasUserMessageSubmittedAutomation,
      currentSessionId,
      getCurrentBoundaryKey,
      chatPromptConfig,
      executeAssistantStream,
      buildRequestMessages,
      deleteMessage: async (sessionId, messageId) => {
        await chatSessionService.deleteMessage(sessionId, messageId);
      },
      triggerUserMessageSubmitted,
      onSessionSaved,
      onInvalidCanonicalResponse: currentSessionId
        ? () => void triggerChatHistoryReconciliation(queryClient, currentSessionId, "mutation-completion")
        : undefined,
    },
  );

  const { sendMessage, cancelSendPreparation, saveDecisionPair } = useChatFacadeSendMessage({
    isTempMode,
    currentSessionId,
    isLoading,
    activeBranchMessages,
    chatPromptConfig,
    hasUserMessageSubmittedAutomation,
    addMessage,
    removeMessage,
    activeMessageId,
    setActiveMessageId,
    triggerUserMessageSubmitted,
    executeAssistantStream,
    applyCanonicalMessage,
    onSessionSaved,
    buildRequestMessages,
    onGenerationPendingChange,
    queryClient,
  });

  return { messageActions, sendMessage, cancelSendPreparation, saveDecisionPair };
};
