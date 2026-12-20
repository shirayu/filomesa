import { useCallback, useMemo } from "react";
import type { ChatMessageListSectionProps } from "@/features/chat/components/pageSections/ChatMessageListSection";
import type { DecisionAction } from "@/features/chat/decision/useDecisionAction";
import type { useChatPageHandlers } from "@/features/chat/facade/useChatPageHandlers";
import type { useChatPageState } from "@/features/chat/facade/useChatPageState";
import { createChatBoundaryKeyForSessionState } from "@/features/chat/shared/chatBoundaryKey";
import type { Message } from "@/types/chat";
import type { OperationError } from "@/types/errors";
import type { MessageId } from "@/types/semantic-types.gen";

type ChatPageState = ReturnType<typeof useChatPageState>;
type ChatPageHandlers = ReturnType<typeof useChatPageHandlers>;

const hasPartialAssistantMessage = (message: Message | undefined): boolean =>
  message?.role === "assistant" &&
  message.parts.some((part) => {
    if (part.type === "text") return typeof part.text === "string" && part.text.trim() !== "";
    if (part.type === "reasoning") return typeof part.thinking === "string" && part.thinking.trim() !== "";
    return false;
  });

const projectProviderFailure = (
  error: OperationError | null,
  messages: Message[],
): { summary: string; detail: string; context?: Record<string, unknown> } | undefined => {
  const latestMessage = messages.at(-1);
  if (error?.source !== "api" || !error.detail || !hasPartialAssistantMessage(latestMessage)) return undefined;
  return {
    summary: error.message,
    detail: error.detail,
    ...(error.context ? { context: error.context } : {}),
  };
};

type UseChatMessageListPropsParams = {
  state: ChatPageState;
  handlers: Pick<
    ChatPageHandlers,
    | "handleRegenerateMessage"
    | "handleContinueMessage"
    | "handleEditMessage"
    | "handleResendUserMessage"
    | "handleDeleteMessage"
    | "handleDeleteMessageWithSiblings"
  >;
  copyMessageContent: (content: string) => Promise<void>;
  decision?: DecisionAction;
};

export const useChatMessageListProps = ({
  state,
  handlers,
  copyMessageContent,
  decision,
}: UseChatMessageListPropsParams): ChatMessageListSectionProps => {
  const {
    chat: {
      data: {
        messages,
        error,
        projectedAssistantEditContinuationMessageIds,
        beginAssistantEditContinuationProjection,
        clearAssistantEditContinuationProjection,
        isLoading,
        modelLoading,
        streamingMessageId,
        regeneratingMessageId,
        resendingMessageId,
        chatTree,
        activeMessageId,
        setActiveMessageId,
      },
    },
    ui: {
      registerScrollToLatest,
      registerRelativeNavigation,
      registerMessageNavigationOpen,
      registerMessageSearchOpen,
      onFollowStateChange,
      onVisibleMessageRangeChange,
    },
    session: {
      isTempMode,
      currentSessionId,
      jumpToMessageId,
      clearJumpToMessageId,
      onMessageEditDraftStateChange,
      mutationUnavailableReason,
      applyPendingRemoteChange,
    },
    meta: { setting, pendingRemotePresentation },
    models: { availableModels, selectedModel },
    params: { structuredOutput },
    helpers: { mergeChatParams },
  } = state;
  const {
    handleRegenerateMessage,
    handleContinueMessage,
    handleEditMessage,
    handleResendUserMessage,
    handleDeleteMessage,
    handleDeleteMessageWithSiblings,
  } = handlers;

  const canPersistMessages = isTempMode || Boolean(currentSessionId);
  const canEditMessages = canPersistMessages && !mutationUnavailableReason;
  const scrollBoundaryKey = createChatBoundaryKeyForSessionState({ isTempMode, currentSessionId });
  const currentModel = availableModels.find((model) => model.id === selectedModel);
  const providerFailure = projectProviderFailure(error, messages);
  const imageAttachDisabled = currentModel?.capabilities?.image_input === "unsupported";
  const audioAttachDisabled = currentModel?.capabilities?.audio_input === "unsupported";
  const handleJumpToMessage = useCallback(
    (messageId: MessageId) => {
      mergeChatParams({ messageId });
    },
    [mergeChatParams],
  );

  const pendingSnapshot = pendingRemotePresentation.pendingSnapshot;
  const presentation = useMemo(() => {
    const pendingRemoteUpdate =
      pendingSnapshot?.displayHint.kind === "sibling-added"
        ? {
            targetMessageId: pendingSnapshot.displayHint.targetMessageId,
            onApply: applyPendingRemoteChange,
          }
        : undefined;
    if (!pendingRemoteUpdate && !providerFailure) return undefined;
    return {
      ...(pendingRemoteUpdate ? { pendingRemoteUpdate } : {}),
      ...(providerFailure ? { providerFailure } : {}),
    };
  }, [pendingSnapshot, applyPendingRemoteChange, providerFailure]);

  return useMemo(
    () => ({
      conversation: {
        messages,
        chatTree,
        activeMessageId,
        scrollBoundaryKey,
      },
      activity: {
        projectedAssistantEditContinuationMessageIds,
        streamingMessageId,
        modelLoading,
        regeneratingMessageId,
        resendingMessageId,
      },
      capabilities: {
        isLoading,
        canEditMessages,
        imageAttachDisabled,
        audioAttachDisabled,
        persistedMutationUnavailableReason: mutationUnavailableReason,
        sessionOpenScrollPosition: setting.settings.chat.session_display.session_open_scroll_position,
        showGenerationTime: setting.settings.chat.session_display.show_generation_time,
        keepGenerationTimeAfterCompletion: setting.settings.chat.session_display.keep_generation_time_after_completion,
      },
      controllers: {
        itemCommands: {
          beginAssistantEditContinuationProjection,
          clearAssistantEditContinuationProjection,
          onCopyMessage: copyMessageContent,
          onRegenerate: handleRegenerateMessage,
          onContinue: handleContinueMessage,
          onEditMessage: handleEditMessage,
          onResendUserMessage: canPersistMessages ? handleResendUserMessage : undefined,
          onReuseDecisionInput: canPersistMessages ? decision?.openReuse : undefined,
        },
        viewport: {
          onDeleteMessage: canPersistMessages ? handleDeleteMessage : undefined,
          onDeleteMessageWithSiblings: canPersistMessages ? handleDeleteMessageWithSiblings : undefined,
          onSelectMessage: setActiveMessageId,
          onScrollReady: registerScrollToLatest,
          onRelativeNavigationReady: registerRelativeNavigation,
          onMessageNavigationOpenReady: registerMessageNavigationOpen,
          onMessageSearchOpenReady: registerMessageSearchOpen,
          jumpToMessageId,
          onJumpToMessageHandled: clearJumpToMessageId,
          onJumpToMessage: handleJumpToMessage,
          onFollowStateChange,
          onMessageEditDraftStateChange,
          onVisibleMessageRangeChange,
        },
      },
      presentation,
      isTempMode,
      structuredOutputActive: structuredOutput.isActive,
    }),
    [
      messages,
      projectedAssistantEditContinuationMessageIds,
      beginAssistantEditContinuationProjection,
      clearAssistantEditContinuationProjection,
      isLoading,
      modelLoading,
      streamingMessageId,
      copyMessageContent,
      handleRegenerateMessage,
      handleContinueMessage,
      handleEditMessage,
      handleResendUserMessage,
      decision?.openReuse,
      isTempMode,
      handleDeleteMessage,
      handleDeleteMessageWithSiblings,
      regeneratingMessageId,
      resendingMessageId,
      chatTree,
      activeMessageId,
      setActiveMessageId,
      registerScrollToLatest,
      registerRelativeNavigation,
      registerMessageNavigationOpen,
      registerMessageSearchOpen,
      canPersistMessages,
      canEditMessages,
      imageAttachDisabled,
      audioAttachDisabled,
      mutationUnavailableReason,
      setting.settings.chat.session_display.session_open_scroll_position,
      setting.settings.chat.session_display.show_generation_time,
      setting.settings.chat.session_display.keep_generation_time_after_completion,
      scrollBoundaryKey,
      jumpToMessageId,
      clearJumpToMessageId,
      handleJumpToMessage,
      onFollowStateChange,
      onMessageEditDraftStateChange,
      onVisibleMessageRangeChange,
      presentation,
      structuredOutput.isActive,
    ],
  );
};
