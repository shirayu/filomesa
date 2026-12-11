import { useCallback, useEffect, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { useModalActivity } from "@/components/ui/modal-activity";
import { useMessageEditing, useMessageJumpTarget, useMessageScroll } from "@/features/chat/messages/hooks";
import { getActiveBranchEntryId } from "@/features/chat/messages/tree/selectors";
import { CHAT_BOUNDARY_KEYS } from "@/features/chat/shared/chatBoundaryKey";
import type { MessageId } from "@/types/semantic-types.gen";
import type { MessageListProps } from "./MessageList.types";
import { MessageListViewport } from "./MessageListViewport";
import { useDeferredMessageListState } from "./useDeferredMessageListState";
import { useMessageListEdgeNavigation } from "./useMessageListEdgeNavigation";
import { useMessageListItemContent } from "./useMessageListItemContent";
import { useMessageListRelativeNavigation } from "./useMessageListRelativeNavigation";
import { useMessageListSearch } from "./useMessageListSearch";
import { useMessageListStreamingState } from "./useMessageListStreamingState";
import { useMessageListViewportCallbacks } from "./useMessageListViewportCallbacks";
export const MessageList = ({
  conversation,
  activity,
  capabilities,
  controllers,
  presentation,
  view,
}: MessageListProps) => {
  const { t } = useTranslation();
  const { messages, chatTree, activeMessageId, scrollBoundaryKey } = conversation;
  const {
    projectedAssistantEditContinuationMessageIds,
    streamingMessageId,
    modelLoading,
    regeneratingMessageId,
    resendingMessageId,
  } = activity;
  const {
    isLoading,
    canEditMessages,
    imageAttachDisabled,
    audioAttachDisabled,
    persistedMutationUnavailableReason,
    sessionOpenScrollPosition,
    showGenerationTime = true,
    keepGenerationTimeAfterCompletion = false,
  } = capabilities;
  const {
    beginAssistantEditContinuationProjection,
    clearAssistantEditContinuationProjection,
    onCopyMessage,
    onRegenerate,
    onContinue,
    onEditMessage,
    onResendUserMessage,
    onReuseDecisionInput,
  } = controllers.itemCommands;
  const {
    onDeleteMessage,
    onDeleteMessageWithSiblings,
    onSelectMessage,
    onScrollReady,
    onRelativeNavigationReady,
    jumpToMessageId = null,
    onJumpToMessageHandled,
    onJumpToMessage,
    onMessageNavigationOpenReady,
    onMessageSearchOpenReady,
    onFollowStateChange,
    onMessageEditDraftStateChange,
    onVisibleMessageRangeChange,
  } = controllers.viewport;
  const [expandedReasoningMessageIds, setExpandedReasoningMessageIds] = useState<Record<MessageId, boolean>>({});
  const { deferredMessages, deferredChatTree, deferredActiveMessageId } = useDeferredMessageListState({
    messages,
    chatTree,
    activeMessageId,
  });
  const { isModalActive } = useModalActivity();
  const {
    state: editingState,
    actions: {
      startEdit,
      saveEdit,
      saveEditWithDescendants,
      saveEditAndSubmit,
      cancelEdit,
      confirmDiscard,
      setIsDiscardDialogOpen,
      handleEditContainerBlur,
      registerEditFieldset,
      setIsAttachMenuOpen,
      setIsTextAttachmentEditorDirty,
      setEditedContent,
      editAttachments: editAttachmentActions,
      editAudioAttachments: editAudioAttachmentActions,
      editTextAttachments: editTextAttachmentActions,
      addLibraryAttachment,
      getLibraryAttachmentDisabledReason,
      removeLibraryAttachment,
      reorderAttachments,
    },
  } = useMessageEditing({
    messages,
    onEditMessage,
    onContinue,
    beginAssistantEditContinuationProjection,
    clearAssistantEditContinuationProjection,
    attachmentCapabilities: { imageAttachDisabled, audioAttachDisabled },
    interactionContext: {
      boundaryKey: scrollBoundaryKey ?? CHAT_BOUNDARY_KEYS.new,
      isModalActive,
      onMessageEditDraftStateChange,
    },
  });
  const { editingMessage, editDraft, editAttachments, editAudioAttachments, editTextAttachments } = editingState;
  const hasMessageEditDraft = editDraft !== null;
  useEffect(() => {
    onMessageEditDraftStateChange?.(hasMessageEditDraft);
    return () => onMessageEditDraftStateChange?.(false);
  }, [hasMessageEditDraft, onMessageEditDraftStateChange]);
  const {
    vListRef,
    scrollToBottom,
    isAutoScrollPaused,
    pauseAutoScroll,
    resumeAutoScroll,
    handleScroll,
    handleUserScrollIntent: handleScrollUserIntent,
    handleProgrammaticNavigationIntent,
    editingTargetRef,
    editingViewportRef,
    isEditingMessageVisible,
    scrollToEditingMessage,
  } = useMessageScroll(messages, isLoading, streamingMessageId, {
    scrollBoundaryKey,
    sessionOpenScrollPosition,
    editingMessageId: editingMessage?.id ?? null,
  });
  const { handleJumpHandled, handlePauseAutoScroll, handleResumeAutoScroll, handleScrollToEditor } =
    useMessageListViewportCallbacks({
      onJumpToMessageHandled,
      pauseAutoScroll,
      resumeAutoScroll,
      scrollToEditingMessage,
    });
  const { highlightedMessageId } = useMessageJumpTarget(deferredMessages, vListRef, jumpToMessageId, handleJumpHandled);
  const { streamingItemIndex, generationProgressMessage } = useMessageListStreamingState({
    deferredMessages,
    streamingMessageId,
    showGenerationTime,
    keepGenerationTimeAfterCompletion,
  });
  // branchEntryId identifies which sibling branch is currently displayed (e.g. editing
  // `m2` in `m1 -> a1 -> m2 -> a2` creates a sibling `edited-m2 -> edited-a2`; branchEntryId
  // becomes `edited-m2`). It is null for a plain, never-edited branch.
  //
  // This feeds MessageListViewport's VList key below: when the same array index (0, 1, ...)
  // suddenly points at a different message identity (branch switch) instead of just growing
  // (normal append), virtua's per-item height cache can get stuck reporting the item as
  // unmeasured/hidden. Changing the key forces a clean remount only on an actual branch
  // switch, not on every append or streaming content update.
  const branchEntryId = useMemo(
    () => getActiveBranchEntryId(deferredChatTree, deferredActiveMessageId),
    [deferredChatTree, deferredActiveMessageId],
  );
  const viewportRemountKey = `${scrollBoundaryKey ?? CHAT_BOUNDARY_KEYS.new}:${branchEntryId ?? "base"}`;
  const { resetCursor } = useMessageListRelativeNavigation({
    messages: deferredMessages,
    vListRef,
    remountKey: viewportRemountKey,
    onProgrammaticNavigationIntent: handleProgrammaticNavigationIntent,
    onRelativeNavigationReady,
  });
  const handleScrollToEdge = useMessageListEdgeNavigation({
    totalCount: deferredMessages.length,
    vListRef,
    onProgrammaticNavigationIntent: handleProgrammaticNavigationIntent,
    onNavigationCursorReset: resetCursor,
  });
  const messageSearch = useMessageListSearch({
    messages: deferredMessages,
    vListRef,
    onProgrammaticNavigationIntent: handleProgrammaticNavigationIntent,
    onOpenReady: onMessageSearchOpenReady,
  });
  const handleUserScrollIntent = useCallback(() => {
    resetCursor();
    handleScrollUserIntent();
  }, [handleScrollUserIntent, resetCursor]);
  useEffect(() => {
    if (onScrollReady) {
      onScrollReady(scrollToBottom);
    }
  }, [onScrollReady, scrollToBottom]);
  useEffect(() => {
    onFollowStateChange?.(!isAutoScrollPaused);
  }, [onFollowStateChange, isAutoScrollPaused]);
  const itemContent = useMessageListItemContent({
    deferredMessages,
    deferredChatTree,
    deferredActiveMessageId,
    isLoading,
    streamingMessageId,
    regeneratingMessageId,
    resendingMessageId,
    canEditMessages,
    imageAttachDisabled,
    audioAttachDisabled,
    persistedMutationUnavailableReason,
    projectedAssistantEditContinuationMessageIds,
    onSelectMessage,
    onCopyMessage,
    onRegenerate,
    onContinue,
    onResendUserMessage,
    onReuseDecisionInput,
    onDeleteMessage,
    onDeleteMessageWithSiblings,
    ...editingState,
    editAttachmentsState: editAttachments,
    editAudioAttachmentsState: editAudioAttachments,
    editTextAttachmentsState: editTextAttachments,
    startEdit,
    setEditedContent,
    saveEdit,
    saveEditWithDescendants,
    saveEditAndSubmit,
    cancelEdit,
    confirmDiscard,
    setIsDiscardDialogOpen,
    handleEditContainerBlur,
    registerEditFieldset,
    setIsAttachMenuOpen,
    setIsTextAttachmentEditorDirty,
    editAttachmentActions,
    editAudioAttachmentActions,
    editTextAttachmentActions,
    addLibraryAttachment,
    getLibraryAttachmentDisabledReason,
    removeLibraryAttachment,
    reorderAttachments,
    highlightedMessageId,
    expandedReasoningMessageIds,
    setExpandedReasoningMessageIds,
    pendingRemoteUpdate: presentation?.pendingRemoteUpdate,
    editingTargetRef,
    searchQuery: messageSearch.query,
    activeSearchMatch: messageSearch.activeMatch,
  });
  return (
    <MessageListViewport
      items={{ totalCount: deferredMessages.length, itemContent, remountKey: viewportRemountKey }}
      streaming={{
        streamingMessageId,
        modelLoading,
        generationProgressMessage,
        streamingItemIndex,
        pendingLabel: t("chat.roles.assistant"),
      }}
      controller={{
        isAutoScrollPaused,
        onPauseAutoScroll: handlePauseAutoScroll,
        onResumeAutoScroll: handleResumeAutoScroll,
        onUserScrollIntent: handleUserScrollIntent,
        vListRef,
        onScroll: handleScroll,
        editingViewportRef,
        onVisibleMessageRangeChange,
      }}
      editing={{
        isActive: editingMessage !== null,
        isVisible: isEditingMessageVisible,
        onScrollToEditor: handleScrollToEditor,
      }}
      display={{
        isLoading,
        showGenerationTime,
        keepGenerationTimeAfterCompletion,
        className: view?.className,
      }}
      minimap={{
        messages: deferredMessages,
        chatTree: deferredChatTree,
        activeMessageId: deferredActiveMessageId,
        onJumpToMessage: onJumpToMessage ?? (() => undefined),
        onScrollToEdge: handleScrollToEdge,
        onOpenReady: onMessageNavigationOpenReady,
      }}
      search={messageSearch.element}
    />
  );
};
