import { useCallback, useMemo, useRef, useState } from "react";
import { useAttachmentIngestionFeedback } from "@/features/chat/attachments/useAttachmentIngestionFeedback";
import { useClientImageResizeStrategy } from "@/features/chat/hooks/clientImageResizeStrategy";
import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import {
  createSourceEditAttachmentOrder,
  type EditAttachmentOrderEntry,
  type MessageEditDraft,
  removeEditAttachmentOrderKey,
  reorderEditAttachmentOrder,
  replaceEditAttachmentOrderKey,
} from "@/features/chat/messages/editing";
import { CHAT_BOUNDARY_KEYS } from "@/features/chat/shared/chatBoundaryKey";
import { useTimeoutScheduler } from "@/hooks/useTimeoutScheduler";
import { useUserSetting } from "@/hooks/useUserSetting";
import { USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";
import type { Message } from "@/types/chat";
import type { TextAttachmentIdentity } from "@/types/semantic-types.gen";
import { useMessageEditAttachments } from "./useMessageEditAttachments";
import { useMessageEditAudioAttachments } from "./useMessageEditAudioAttachments";
import type { MessageEditingActions, MessageEditingState, UseMessageEditingProps } from "./useMessageEditing.types";
import { useMessageEditingAttachmentActions } from "./useMessageEditingAttachmentActions";
import { useMessageEditingDropTarget } from "./useMessageEditingDropTarget";
import { useMessageEditingLibraryAttachments } from "./useMessageEditingLibraryAttachments";
import { useMessageEditingLifecycle } from "./useMessageEditingLifecycle";
import { useMessageEditSaveActions } from "./useMessageEditSaveActions";
import { useMessageEditTextAttachments } from "./useMessageEditTextAttachments";

export type { MessageEditingActions, MessageEditingState, UseMessageEditingProps } from "./useMessageEditing.types";

/** Owns message edit state above the virtualized message item lifecycle. */
export function useMessageEditing({
  messages,
  onEditMessage,
  onContinue,
  beginAssistantEditContinuationProjection,
  clearAssistantEditContinuationProjection,
  attachmentCapabilities: { imageAttachDisabled = false, audioAttachDisabled = false } = {},
  interactionContext: {
    boundaryKey = CHAT_BOUNDARY_KEYS.temp,
    isModalActive = false,
    onMessageEditDraftStateChange,
  } = {},
}: UseMessageEditingProps): {
  state: MessageEditingState;
  actions: MessageEditingActions;
} {
  const [editingMessage, setEditingMessage] = useState<Message | null>(null);
  const [initialTextAttachmentEditorKey, setInitialTextAttachmentEditorKey] = useState<TextAttachmentIdentity | null>(
    null,
  );
  const [editedContent, setEditedContent] = useState("");
  const [isDiscardDialogOpen, setIsDiscardDialogOpen] = useState(false);
  const [editAttachmentOrder, setEditAttachmentOrder] = useState<EditAttachmentOrderEntry[]>([]);
  const appendPendingEditAttachmentOrder = useCallback((entries: readonly EditAttachmentOrderEntry[]) => {
    if (entries.length === 0) return;
    setEditAttachmentOrder((current) => [...current, ...entries]);
  }, []);
  const removeEditAttachmentOrder = useCallback((key: EditAttachmentOrderEntry["key"]) => {
    setEditAttachmentOrder((current) => removeEditAttachmentOrderKey(current, key));
  }, []);
  const replaceEditAttachmentOrder = useCallback(
    (previousKey: EditAttachmentOrderEntry["key"], nextKey: EditAttachmentOrderEntry["key"]) => {
      setEditAttachmentOrder((current) => replaceEditAttachmentOrderKey(current, previousKey, nextKey));
    },
    [],
  );
  const editTextareaRef = useRef<HTMLTextAreaElement>(null);
  const focusScheduler = useTimeoutScheduler();
  const { setting } = useUserSetting();
  const clientImageResizeStrategy = useClientImageResizeStrategy(setting);
  const editAttachments = useMessageEditAttachments({
    client_image_resize_effective:
      setting.client_image_resize_effective ?? USER_SETTING_DEFAULTS.client_image_resize_effective,
    client_image_resize_policy: setting.client_image_resize_policy,
    client_image_resize_strategy: clientImageResizeStrategy,
    onPendingAdded: appendPendingEditAttachmentOrder,
  });
  const editAudioAttachments = useMessageEditAudioAttachments({ onPendingAdded: appendPendingEditAttachmentOrder });
  const textAttachmentLimits = useMemo(
    () => ({
      messageMaxBytes: setting.message_text_max_bytes ?? USER_SETTING_DEFAULTS.message_text_max_bytes,
    }),
    [setting.message_text_max_bytes],
  );
  const editTextAttachments = useMessageEditTextAttachments({
    limits: textAttachmentLimits,
    messageText: editedContent,
    onPendingAdded: appendPendingEditAttachmentOrder,
  });
  const { reportIngestion } = useAttachmentIngestionFeedback();
  const {
    libraryAttachments: editLibraryAttachments,
    addLibraryAttachment,
    getLibraryAttachmentDisabledReason,
    removeLibraryAttachment,
    clearLibraryAttachments,
  } = useMessageEditingLibraryAttachments({
    imageState: editAttachments.state,
    audioState: editAudioAttachments.state,
    setAttachmentOrder: setEditAttachmentOrder,
    imageAttachDisabled,
    audioAttachDisabled,
  });
  const { editAttachmentActions, editAudioAttachmentActions, editTextAttachmentActions } =
    useMessageEditingAttachmentActions({
      editAttachments,
      editAudioAttachments,
      editTextAttachments,
      reportIngestion,
      removeEditAttachmentOrder,
      replaceEditAttachmentOrder,
    });
  const editDraft: MessageEditDraft | null = editingMessage
    ? {
        textContent: editedContent,
        retainedImageParts: [
          ...editAttachments.state.retainedImageParts,
          ...editLibraryAttachments.flatMap((attachment) =>
            attachment.kind === "image" && attachment.part.type === "image" ? [attachment.part] : [],
          ),
        ],
        pendingImages: editAttachments.state.pendingImages,
        retainedAudioParts: [
          ...editAudioAttachments.state.retainedAudioParts,
          ...editLibraryAttachments.flatMap((attachment) =>
            attachment.kind === "audio" && attachment.part.type === "input_audio" ? [attachment.part] : [],
          ),
        ],
        pendingAudios: editAudioAttachments.state.pendingAudios,
        retainedTextAttachmentParts: editTextAttachments.state.retainedTextAttachmentParts,
        pendingTextFiles: editTextAttachments.state.pendingTextFiles,
      }
    : null;
  const closeEditor = useCallback(
    (afterSave?: () => void) => {
      onMessageEditDraftStateChange?.(false);
      setEditingMessage(null);
      setInitialTextAttachmentEditorKey(null);
      setEditedContent("");
      setEditAttachmentOrder([]);
      clearLibraryAttachments();
      afterSave?.();
    },
    [clearLibraryAttachments, onMessageEditDraftStateChange],
  );
  const clearEditAttachmentOrder = useCallback(() => {
    setEditAttachmentOrder([]);
  }, []);
  const reorderAttachments = useCallback((fromIndex: number, toIndex: number) => {
    setEditAttachmentOrder((current) => reorderEditAttachmentOrder(current, fromIndex, toIndex));
  }, []);
  const { isSavingEdit, invalidateOperation, saveEdit, saveEditWithDescendants, saveEditAndSubmit } =
    useMessageEditSaveActions({
      context: {
        messages,
        editingMessage,
        editedContent,
        boundaryKey,
        attachmentOrder: editAttachmentOrder,
        libraryAttachments: editLibraryAttachments,
      },
      persistence: {
        onEditMessage,
        onContinue,
      },
      projection: {
        beginAssistantEditContinuationProjection,
        clearAssistantEditContinuationProjection,
      },
      attachments: {
        editAttachments,
        editAudioAttachments,
        editTextAttachments,
      },
      editor: {
        closeEditor,
      },
    });
  const {
    cancelEdit,
    confirmDiscard,
    handleEditContainerBlur,
    registerEditFieldset,
    setIsAttachMenuOpen,
    setIsTextAttachmentEditorDirty,
    markEditOperation,
  } = useMessageEditingLifecycle({
    boundaryKey,
    messages,
    editingMessage,
    editedContent,
    editDraft,
    isSavingEdit,
    isModalActive,
    editAttachmentActions: editAttachments.actions,
    editAudioAttachmentActions: editAudioAttachments.actions,
    editTextAttachmentActions: editTextAttachments.actions,
    discardLibraryAttachments: clearLibraryAttachments,
    clearAttachmentOrder: clearEditAttachmentOrder,
    invalidateOperation,
    setEditingMessage,
    setEditedContent,
    setInitialTextAttachmentEditorKey,
    setIsDiscardDialogOpen,
  });
  const editDropDisplay = useMessageEditingDropTarget({
    editing: editingMessage !== null,
    isSaving: isSavingEdit,
    isImageUploading: editAttachments.state.isUploading,
    imageCount: editAttachments.state.retainedImageParts.length + editAttachments.state.pendingImages.length,
    isAudioUploading: editAudioAttachments.state.isUploading,
    audioCount: editAudioAttachments.state.retainedAudioParts.length + editAudioAttachments.state.pendingAudios.length,
    imageActions: editAttachmentActions,
    audioActions: editAudioAttachmentActions,
    textActions: editTextAttachmentActions,
    reportIngestion,
  });
  const startEdit = useCallback(
    (message: Message, options?: { textAttachmentIdentity?: TextAttachmentIdentity }) => {
      markEditOperation();
      setEditingMessage(message);
      setEditAttachmentOrder(createSourceEditAttachmentOrder(message));
      clearLibraryAttachments();
      setInitialTextAttachmentEditorKey(options?.textAttachmentIdentity ?? null);
      setEditedContent(extractDisplayText(message));
      editAttachments.actions.begin(message);
      editAudioAttachments.actions.begin(message);
      editTextAttachments.actions.begin(message);
      focusScheduler.schedule(() => {
        editTextareaRef.current?.focus();
        const textarea = editTextareaRef.current;
        if (textarea) {
          textarea.selectionStart = textarea.value.length;
          textarea.selectionEnd = textarea.value.length;
        }
      }, 0);
    },
    [
      focusScheduler,
      editAttachments.actions,
      editAudioAttachments.actions,
      editTextAttachments.actions,
      markEditOperation,
      clearLibraryAttachments,
    ],
  );
  return {
    state: {
      editingMessage,
      initialTextAttachmentEditorKey,
      editedContent,
      canKeepDescendants:
        editingMessage?.id !== undefined &&
        messages.findIndex((message) => message.id === editingMessage.id) < messages.length - 1,
      editDraft,
      isSavingEdit,
      isDiscardDialogOpen,
      editTextareaRef,
      editingTargetRef: null,
      editAttachments: editAttachments.state,
      editAudioAttachments: editAudioAttachments.state,
      editTextAttachments: editTextAttachments.state,
      editDropDisplay,
      attachmentOrder: editAttachmentOrder,
      editLibraryAttachments,
      imageAttachDisabled,
      audioAttachDisabled,
    },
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
  };
}
