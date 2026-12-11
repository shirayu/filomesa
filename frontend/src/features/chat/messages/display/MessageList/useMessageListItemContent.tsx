import { useCallback } from "react";
import type { ContinueMessageCommand } from "@/features/chat/messages/editing";
import type {
  MessageEditingActions,
  MessageEditingState,
} from "@/features/chat/messages/hooks/useMessageEditing.types";
import type { ChatTree, Message } from "@/types/chat";
import type { MessageId } from "@/types/semantic-types.gen";
import { ChatMessageItem } from "../../ChatMessageItem";
import type { MessageRemoteUpdateAffordance } from "../../ChatMessageItem.types";
import { toggleReasoningExpanded } from "./MessageList.helpers";
import type { MessageSearchMatch } from "./useMessageSearch";

interface UseMessageListItemContentParams
  extends Omit<MessageEditingState, "editAttachments" | "editAudioAttachments" | "editTextAttachments">,
    Omit<MessageEditingActions, "editAttachments" | "editAudioAttachments" | "editTextAttachments"> {
  deferredMessages: Message[];
  deferredChatTree: ChatTree;
  deferredActiveMessageId: MessageId | null;
  isLoading: boolean;
  streamingMessageId: MessageId | null;
  regeneratingMessageId: MessageId | null;
  resendingMessageId: MessageId | null;
  canEditMessages: boolean;
  persistedMutationUnavailableReason?: string;
  projectedAssistantEditContinuationMessageIds?: ReadonlySet<MessageId>;
  onSelectMessage: (messageId: MessageId | null) => void;
  onCopyMessage: (content: string) => Promise<void>;
  onRegenerate: (messageId: MessageId) => void | Promise<void>;
  onContinue?: (command: ContinueMessageCommand) => void | Promise<void>;
  onResendUserMessage?: (messageId: MessageId) => void | Promise<void>;
  onReuseDecisionInput?: (message: Message) => void;
  onDeleteMessage?: (messageId: MessageId) => Promise<void>;
  onDeleteMessageWithSiblings?: (messageId: MessageId) => Promise<void>;
  highlightedMessageId: MessageId | string | null;
  expandedReasoningMessageIds: Record<MessageId, boolean>;
  setExpandedReasoningMessageIds: (
    updater: (current: Record<MessageId, boolean>) => Record<MessageId, boolean>,
  ) => void;
  editAttachmentsState: MessageEditingState["editAttachments"];
  editAudioAttachmentsState: MessageEditingState["editAudioAttachments"];
  editTextAttachmentsState: MessageEditingState["editTextAttachments"];
  editAttachmentActions: MessageEditingActions["editAttachments"];
  editAudioAttachmentActions: MessageEditingActions["editAudioAttachments"];
  editTextAttachmentActions: MessageEditingActions["editTextAttachments"];
  pendingRemoteUpdate?: MessageRemoteUpdateAffordance;
  editingTargetRef: (node: HTMLElement | null) => void;
  searchQuery: string;
  activeSearchMatch: MessageSearchMatch | null;
}

/**
 * Builds MessageListViewport's per-item renderer. Split out of MessageList itself purely by size
 * (the callback's own dependency list is long because ChatMessageItem's props are), not by a new
 * responsibility boundary.
 */
export const useMessageListItemContent = (params: UseMessageListItemContentParams) => {
  const {
    deferredMessages,
    deferredChatTree,
    deferredActiveMessageId,
    isLoading,
    streamingMessageId,
    regeneratingMessageId,
    resendingMessageId,
    canEditMessages,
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
    editingMessage,
    initialTextAttachmentEditorKey,
    editedContent,
    editDraft,
    isSavingEdit,
    isDiscardDialogOpen,
    editTextareaRef,
    editAttachmentsState,
    editAudioAttachmentsState,
    editTextAttachmentsState,
    editDropDisplay,
    editLibraryAttachments,
    attachmentOrder,
    addLibraryAttachment,
    getLibraryAttachmentDisabledReason,
    removeLibraryAttachment,
    reorderAttachments,
    imageAttachDisabled,
    audioAttachDisabled,
    editAttachmentActions,
    editAudioAttachmentActions,
    editTextAttachmentActions,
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
    highlightedMessageId,
    expandedReasoningMessageIds,
    setExpandedReasoningMessageIds,
    pendingRemoteUpdate,
    editingTargetRef,
    searchQuery,
    activeSearchMatch,
  } = params;

  const handleReasoningExpandedChange = useCallback(
    (messageId: MessageId, open: boolean) => {
      setExpandedReasoningMessageIds((current) => toggleReasoningExpanded(current, messageId, open));
    },
    [setExpandedReasoningMessageIds],
  );

  return useCallback(
    // biome-ignore lint/complexity/noExcessiveCognitiveComplexity: the virtualized item callback owns the complete edit interaction contract
    (index: number) => {
      const message = deferredMessages[index];
      const isEditingThis = editingMessage?.id === message.id;
      const isProjectedAssistantEditContinuation = message.id
        ? projectedAssistantEditContinuationMessageIds?.has(message.id) === true
        : false;
      return (
        <ChatMessageItem
          key={message.id ?? `message-${index}`}
          item={{ message, index, isLoading }}
          branch={{ chatTree: deferredChatTree, onSelectMessage }}
          selection={{
            activeMessageId: deferredActiveMessageId,
            editingMessageId: editingMessage?.id ?? null,
          }}
          streamingMessageId={streamingMessageId}
          regeneratingMessageId={regeneratingMessageId}
          resendingMessageId={resendingMessageId}
          actions={{
            onCopyMessage,
            onRegenerate,
            onContinue,
            onResendUserMessage,
            onReuseDecisionInput,
            onDeleteMessage,
            onDeleteMessageWithSiblings,
          }}
          editing={{
            editingMessage,
            initialTextAttachmentEditorKey: isEditingThis ? initialTextAttachmentEditorKey : null,
            editedContent: isEditingThis ? editedContent : "",
            canKeepDescendants:
              isEditingThis &&
              deferredMessages.findIndex((item) => item.id === editingMessage?.id) < deferredMessages.length - 1,
            editDraft,
            isSavingEdit: isEditingThis ? isSavingEdit : false,
            isDiscardDialogOpen: isEditingThis ? isDiscardDialogOpen : false,
            editTextareaRef,
            editingTargetRef: isEditingThis ? editingTargetRef : null,
            editAttachments: editAttachmentsState,
            editAudioAttachments: editAudioAttachmentsState,
            editTextAttachments: editTextAttachmentsState,
            editDropDisplay,
            editLibraryAttachments: isEditingThis ? editLibraryAttachments : [],
            attachmentOrder: isEditingThis ? attachmentOrder : [],
            imageAttachDisabled,
            audioAttachDisabled,
          }}
          editingActions={{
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
            editAttachments: editAttachmentActions,
            editAudioAttachments: editAudioAttachmentActions,
            editTextAttachments: editTextAttachmentActions,
            addLibraryAttachment,
            getLibraryAttachmentDisabledReason,
            removeLibraryAttachment,
            reorderAttachments,
          }}
          display={{
            reasoning: {
              isExpanded: Boolean(message.id && expandedReasoningMessageIds[message.id]),
              onExpandedChange: (open) => {
                if (message.id) handleReasoningExpandedChange(message.id, open);
              },
            },
            editEligibility: {
              canEditMessage: canEditMessages,
              isProjectedAssistantEditContinuation,
              persistedMutationUnavailableReason,
            },
            view: {
              isJumpHighlighted: message.id !== null && message.id === highlightedMessageId,
            },
            search: searchQuery
              ? {
                  query: searchQuery,
                  activeMatchStart: activeSearchMatch?.messageId === message.id ? activeSearchMatch.textIndex : null,
                  isActive: activeSearchMatch?.messageId === message.id,
                }
              : undefined,
            pendingRemoteUpdate,
          }}
        />
      );
    },
    [
      deferredMessages,
      deferredChatTree,
      deferredActiveMessageId,
      isLoading,
      streamingMessageId,
      regeneratingMessageId,
      resendingMessageId,
      canEditMessages,
      persistedMutationUnavailableReason,
      projectedAssistantEditContinuationMessageIds,
      editingMessage,
      initialTextAttachmentEditorKey,
      editedContent,
      isSavingEdit,
      isDiscardDialogOpen,
      editTextareaRef,
      onSelectMessage,
      onCopyMessage,
      onRegenerate,
      onContinue,
      onResendUserMessage,
      onReuseDecisionInput,
      onDeleteMessage,
      onDeleteMessageWithSiblings,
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
      expandedReasoningMessageIds,
      handleReasoningExpandedChange,
      editAttachmentsState,
      editAudioAttachmentsState,
      editTextAttachmentsState,
      editAttachmentActions,
      editAudioAttachmentActions,
      editTextAttachmentActions,
      editDropDisplay,
      editLibraryAttachments,
      attachmentOrder,
      addLibraryAttachment,
      getLibraryAttachmentDisabledReason,
      removeLibraryAttachment,
      reorderAttachments,
      imageAttachDisabled,
      audioAttachDisabled,
      highlightedMessageId,
      editDraft,
      pendingRemoteUpdate,
      editingTargetRef,
      searchQuery,
      activeSearchMatch,
    ],
  );
};
