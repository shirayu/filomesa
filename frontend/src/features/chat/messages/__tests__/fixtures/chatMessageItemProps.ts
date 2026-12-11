import type { ComponentProps } from "react";
import { trustedByteSize } from "@/types/semantic-types.gen";
import type { ChatMessageItem } from "../../ChatMessageItem";

type ChatMessageItemProps = ComponentProps<typeof ChatMessageItem>;
export type ChatMessageItemFixtureProps = {
  message: ChatMessageItemProps["item"]["message"];
  index: ChatMessageItemProps["item"]["index"];
  isLoading: ChatMessageItemProps["item"]["isLoading"];
  chatTree: ChatMessageItemProps["branch"]["chatTree"];
  onSelectMessage: ChatMessageItemProps["branch"]["onSelectMessage"];
  activeMessageId: ChatMessageItemProps["selection"]["activeMessageId"];
  editingMessageId: ChatMessageItemProps["selection"]["editingMessageId"];
  streamingMessageId: ChatMessageItemProps["streamingMessageId"];
  regeneratingMessageId: ChatMessageItemProps["regeneratingMessageId"];
  resendingMessageId: ChatMessageItemProps["resendingMessageId"];
  editedContent: ChatMessageItemProps["editing"]["editedContent"];
  isSavingEdit: ChatMessageItemProps["editing"]["isSavingEdit"];
  isDiscardDialogOpen: ChatMessageItemProps["editing"]["isDiscardDialogOpen"];
  editTextareaRef: ChatMessageItemProps["editing"]["editTextareaRef"];
  onCopyMessage: ChatMessageItemProps["actions"]["onCopyMessage"];
  onRegenerate: ChatMessageItemProps["actions"]["onRegenerate"];
  onContinue: ChatMessageItemProps["actions"]["onContinue"];
  onResendUserMessage: ChatMessageItemProps["actions"]["onResendUserMessage"];
  onDeleteMessage: ChatMessageItemProps["actions"]["onDeleteMessage"];
  startEdit: ChatMessageItemProps["editingActions"]["startEdit"];
  saveEdit: ChatMessageItemProps["editingActions"]["saveEdit"];
  saveEditWithDescendants: ChatMessageItemProps["editingActions"]["saveEditWithDescendants"];
  saveEditAndSubmit: ChatMessageItemProps["editingActions"]["saveEditAndSubmit"];
  cancelEdit: ChatMessageItemProps["editingActions"]["cancelEdit"];
  confirmDiscard: ChatMessageItemProps["editingActions"]["confirmDiscard"];
  setIsDiscardDialogOpen: ChatMessageItemProps["editingActions"]["setIsDiscardDialogOpen"];
  handleEditContainerBlur: ChatMessageItemProps["editingActions"]["handleEditContainerBlur"];
  registerEditFieldset?: ChatMessageItemProps["editingActions"]["registerEditFieldset"];
  setIsAttachMenuOpen?: ChatMessageItemProps["editingActions"]["setIsAttachMenuOpen"];
  setIsTextAttachmentEditorDirty?: ChatMessageItemProps["editingActions"]["setIsTextAttachmentEditorDirty"];
  setEditedContent: ChatMessageItemProps["editingActions"]["setEditedContent"];
  canEditMessage: ChatMessageItemProps["display"]["editEligibility"]["canEditMessage"];
  isReasoningExpanded?: ChatMessageItemProps["display"]["reasoning"]["isExpanded"];
  onReasoningExpandedChange?: ChatMessageItemProps["display"]["reasoning"]["onExpandedChange"];
  isProjectedAssistantEditContinuation?: ChatMessageItemProps["display"]["editEligibility"]["isProjectedAssistantEditContinuation"];
  isJumpHighlighted?: NonNullable<ChatMessageItemProps["display"]["view"]>["isJumpHighlighted"];
  pendingRemoteUpdate?: ChatMessageItemProps["display"]["pendingRemoteUpdate"];
};

export const toChatMessageItemProps = (
  defaultProps: ChatMessageItemFixtureProps,
  overrides: Partial<ChatMessageItemFixtureProps> = {},
): ChatMessageItemProps => {
  const props: ChatMessageItemFixtureProps = { ...defaultProps, ...overrides };
  return {
    item: {
      message: props.message,
      index: props.index,
      isLoading: props.isLoading,
    },
    branch: {
      chatTree: props.chatTree,
      onSelectMessage: props.onSelectMessage,
    },
    selection: {
      activeMessageId: props.activeMessageId,
      editingMessageId: props.editingMessageId,
    },
    streamingMessageId: props.streamingMessageId,
    regeneratingMessageId: props.regeneratingMessageId,
    resendingMessageId: props.resendingMessageId,
    actions: {
      onCopyMessage: props.onCopyMessage,
      onRegenerate: props.onRegenerate,
      onContinue: props.onContinue,
      onResendUserMessage: props.onResendUserMessage,
      onDeleteMessage: props.onDeleteMessage,
    },
    editing: {
      editingMessage: null,
      initialTextAttachmentEditorKey: null,
      editedContent: props.editedContent,
      editDraft: null,
      isSavingEdit: props.isSavingEdit,
      isDiscardDialogOpen: props.isDiscardDialogOpen,
      editTextareaRef: props.editTextareaRef,
      editingTargetRef: null,
      editAttachments: {
        retainedImageParts: [],
        pendingImages: [],
        canSave: true,
        isUploading: false,
        knownTotalBytes: trustedByteSize(0),
        exceedsLimit: false,
      },
      editAudioAttachments: {
        retainedAudioParts: [],
        pendingAudios: [],
        canSave: true,
        isUploading: false,
        knownTotalBytes: trustedByteSize(0),
        exceedsLimit: false,
      },
      editTextAttachments: {
        retainedTextAttachmentParts: [],
        pendingTextFiles: [],
        knownTotalBytes: trustedByteSize(0),
        exceedsLimit: false,
        canSave: true,
      },
      editDropDisplay: {
        isTargeted: false,
        isAvailable: false,
        unavailableReason: null,
      },
    },
    editingActions: {
      startEdit: props.startEdit,
      saveEdit: props.saveEdit,
      saveEditWithDescendants: props.saveEditWithDescendants,
      saveEditAndSubmit: props.saveEditAndSubmit,
      cancelEdit: props.cancelEdit,
      confirmDiscard: props.confirmDiscard,
      setIsDiscardDialogOpen: props.setIsDiscardDialogOpen,
      handleEditContainerBlur: props.handleEditContainerBlur,
      registerEditFieldset: props.registerEditFieldset ?? (() => {}),
      setIsAttachMenuOpen: props.setIsAttachMenuOpen ?? (() => {}),
      setIsTextAttachmentEditorDirty: props.setIsTextAttachmentEditorDirty ?? (() => {}),
      setEditedContent: props.setEditedContent,
      editAttachments: {
        begin: () => {},
        ingest: async () => ({ accepted: [], rejected: [] }),
        removeRetained: () => {},
        removePending: () => {},
        retryPending: async () => {},
        buildImageParts: async () => [],
        saveSucceeded: () => {},
        saveFailed: async () => {},
        discard: async () => {},
        getGeneration: () => 0,
      },
      editAudioAttachments: {
        begin: () => {},
        ingest: async () => ({ accepted: [], rejected: [] }),
        removeRetained: () => {},
        removePending: () => {},
        retryPending: async () => {},
        buildAudioParts: async () => [],
        saveSucceeded: () => {},
        saveFailed: async () => {},
        discard: async () => {},
        getGeneration: () => 0,
      },
      editTextAttachments: {
        begin: () => {},
        ingest: async () => ({ accepted: [], rejected: [] }),
        removeRetained: () => {},
        removePending: () => {},
        editRetained: () => ({ ok: false, reason: "empty_text" }),
        editPending: () => ({ ok: false, reason: "empty_text" }),
        buildTextAttachmentParts: () => [],
        saveSucceeded: () => {},
        discard: () => {},
      },
    },
    display: {
      reasoning: {
        isExpanded: props.isReasoningExpanded ?? false,
        onExpandedChange: props.onReasoningExpandedChange ?? (() => {}),
      },
      editEligibility: {
        canEditMessage: props.canEditMessage,
        isProjectedAssistantEditContinuation: props.isProjectedAssistantEditContinuation ?? false,
      },
      view: {
        isJumpHighlighted: props.isJumpHighlighted ?? false,
      },
      pendingRemoteUpdate: props.pendingRemoteUpdate,
    },
  };
};
