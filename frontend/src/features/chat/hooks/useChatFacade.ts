import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import type { UserMessageSubmittedSourceInput } from "@/features/chat/automation/events";
import { triggerChatHistoryReconciliation } from "@/features/chat/sessions/chatHistoryReconciliationTrigger";
import { chatSessionService } from "@/features/chat/sessions/chatSessionService";
import { createLocalStreamLifecycle } from "@/features/chat/sessions/localStreamLifecycle";
import { createChatBoundaryKeyForSessionState } from "@/features/chat/shared/chatBoundaryKey";
import { useApiErrorHandler } from "@/hooks/api/useApiErrorHandler";
import type { ModelLoadingStreamEvent } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import { WORKFLOW_TRIGGER_TYPE } from "@/types/workflow/contracts.gen";
import { buildRequestMessages } from "../services/requestMessages";
import { shouldTriggerStreamTerminalReconciliation } from "./streamTerminalReconciliationPolicy";
import { useExecuteAssistantStream } from "./useChatFacade.executeAssistantStream";
import { useChatFacadeSendMessage } from "./useChatFacade.sendMessageAction";
import type { UseChatFacadeOptions } from "./useChatFacade.types";
import { triggerUserMessageSubmittedAutomation } from "./useChatFacade.userMessageSubmitted";
import { useChatMessageActions } from "./useChatMessageActions";
import { useChatState } from "./useChatState";
import { useChatStreaming } from "./useChatStreaming";
import { toStreamOperationError } from "./useChatStreaming.errors";
import { useStopStreamState } from "./useChatStreaming.stop.hook";
export const useChatFacade = ({
  selectedModel,
  chatParams,
  modelCapabilities,
  chatPromptConfig,
  automationWorkflows,
  onWorkflowDebug,
  onNotification,
  onStreamFinished,
  onSessionSaved,
  onStopPersistedActionOutcome,
  onSessionGone,
  isTempMode = false,
  currentSessionId,
  queryClient,
  localStreamLifecycle: providedLocalStreamLifecycle,
  runWithModelLease,
}: UseChatFacadeOptions) => {
  const [isGenerationPending, setIsGenerationPending] = useState(false);
  const [modelLoading, setModelLoading] = useState<ModelLoadingStreamEvent | null>(null);
  const { t } = useTranslation();
  const { normalizeError } = useApiErrorHandler("chat");
  const localStreamLifecycle = useMemo(
    () => providedLocalStreamLifecycle ?? createLocalStreamLifecycle(),
    [providedLocalStreamLifecycle],
  );
  const hasUserMessageSubmittedAutomation =
    automationWorkflows?.some(
      (workflow) =>
        workflow.enabled &&
        workflow.events.some((event) => event.trigger === WORKFLOW_TRIGGER_TYPE.CHAT_USER_MESSAGE_SUBMITTED),
    ) ?? false;
  const {
    messages,
    activeBranchMessages,
    saveableMessages,
    projectedAssistantEditContinuationMessageIds,
    generationFinalizedVersion,
    isLoading,
    setIsLoading,
    streamingMessageId,
    setStreamingMessageId,
    error,
    setError,
    addMessage,
    beginAssistantEditContinuationProjection,
    clearAssistantEditContinuationProjection,
    initializeStreamBuffer,
    setReasoningPartId,
    updateMessageContent,
    updateMessageReasoning,
    finishStreaming,
    removeMessage,
    removeMessageWithSiblings,
    clearAllMessages,
    loadMessages,
    updateMessageId,
    applyCanonicalMessage,
    resetState,
    chatTree,
    activeMessageId,
    setActiveMessageId,
    loadChatHistory,
    regeneratingMessageId,
    setRegeneratingMessageId,
    resendingMessageId,
    setResendingMessageId,
    messageOperationState,
    setMessageOperationState,
  } = useChatState();
  const currentBoundaryKeyRef = useRef(createChatBoundaryKeyForSessionState({ isTempMode, currentSessionId }));
  currentBoundaryKeyRef.current = createChatBoundaryKeyForSessionState({ isTempMode, currentSessionId });
  const getCurrentBoundaryKey = useCallback(() => currentBoundaryKeyRef.current, []);
  const finishStreamingAndReconcile = useCallback(
    (messageId: Parameters<typeof finishStreaming>[0], data: Parameters<typeof finishStreaming>[1]) => {
      finishStreaming(messageId, data);
      if (data.persisted_chat_message) {
        applyCanonicalMessage(messageId, data.persisted_chat_message);
      }
      const sessionId = currentSessionId;
      if (shouldTriggerStreamTerminalReconciliation(data, sessionId) && sessionId) {
        void triggerChatHistoryReconciliation(queryClient, sessionId, "mutation-completion");
      }
    },
    [applyCanonicalMessage, currentSessionId, finishStreaming, queryClient],
  );
  const streaming = useChatStreaming({
    onContentUpdate: updateMessageContent,
    onReasoningUpdate: updateMessageReasoning,
    onModelLoading: setModelLoading,
    onInitializeStreamBuffer: initializeStreamBuffer,
    onReasoningPartIdAssigned: setReasoningPartId,
    onFinish: finishStreamingAndReconcile,
    onError: setError,
    onRemoveMessage: removeMessage,
    setIsLoading,
    setStreamingMessageId,
    setRegeneratingMessageId,
    setMessageOperationState,
    onStreamFinished,
    localStreamLifecycle,
  });
  const executeAssistantStream = useExecuteAssistantStream({
    streaming,
    setError,
    currentSessionId,
    selectedModel,
    chatParams,
    modelCapabilities,
    chatPromptConfig,
    automationWorkflows,
    onWorkflowDebug,
    onNotification,
    runWithModelLease,
  });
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
    onGenerationPendingChange: setIsGenerationPending,
    queryClient,
  });
  // biome-ignore lint/correctness/useExhaustiveDependencies: Intentionally empty deps - cleanup only on unmount
  useEffect(() => {
    return () => {
      streaming.abort();
    };
  }, []);

  const onStopError = useCallback(
    (stopError: unknown) => {
      setError(toStreamOperationError(stopError, t, normalizeError));
    },
    [setError, t, normalizeError],
  );
  const { stopState, stopMessage, resetStopState } = useStopStreamState({
    currentSessionId,
    streamingMessageId,
    streamingActionId: streaming.streamingActionId,
    isLoading,
    abortLocalStream: streaming.abort,
    onSessionGone,
    onStopError,
    onStopPersistedActionOutcome,
    queryClient,
  });

  const clearChat = useCallback(() => {
    setIsGenerationPending(false);
    streaming.abort();
    resetStopState();
    clearAllMessages();
    resetState();
    setModelLoading(null);
  }, [clearAllMessages, resetState, resetStopState, streaming]);

  const clearError = useCallback(() => {
    setError(null);
  }, [setError]);
  return {
    messages,
    projectedAssistantEditContinuationMessageIds,
    beginAssistantEditContinuationProjection,
    clearAssistantEditContinuationProjection,
    allMessages: saveableMessages,
    isLoading,
    modelLoading,
    isGenerationPending,
    stopState,
    streamingMessageId,
    sendMessage,
    saveDecisionPair,
    cancelSendPreparation,
    regenerateAssistantMessage: messageActions.regenerateAssistantMessage,
    continueAssistantMessage: messageActions.continueAssistantMessage,
    editMessage: messageActions.editMessage,
    resendUserMessage: messageActions.resendUserMessage,
    stopMessage,
    clearChat,
    loadMessages,
    removeMessage,
    removeMessageWithSiblings,
    updateMessageId,
    applyCanonicalMessage,
    error,
    clearError,
    chatTree,
    generationFinalizedVersion,
    activeMessageId,
    setActiveMessageId,
    loadChatHistory,
    regeneratingMessageId,
    resendingMessageId,
    messageOperationState,
  };
};
