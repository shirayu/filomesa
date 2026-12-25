import { type Dispatch, type SetStateAction, useCallback, useEffect, useRef } from "react";
import { isMessageEditDraftDirty, type MessageEditDraft } from "@/features/chat/messages/editing";
import type { ChatBoundaryKey } from "@/features/chat/shared/chatBoundaryKey";
import { useLatestRef } from "@/hooks/useLatestRef";
import type { Message } from "@/types/chat";
import type { TextAttachmentIdentity } from "@/types/semantic-types.gen";
import type { EditContainerBlurEvent } from "./useMessageEditing.types";

interface DiscardActions {
  discard: () => void | Promise<void>;
}

const INLINE_MESSAGE_EDITOR_BOUNDARY_SELECTOR = "[data-inline-message-editor-boundary]";
const INLINE_MESSAGE_EDITOR_INTERACTION_SELECTOR = "[data-inline-message-editor-interaction='retain']";

const isDomElement = (value: unknown): value is Element =>
  typeof value === "object" &&
  value !== null &&
  "nodeType" in value &&
  value.nodeType === 1 &&
  "closest" in value &&
  typeof value.closest === "function";

const isEditorInteractionElement = (value: unknown): boolean =>
  isDomElement(value) &&
  (value.closest(INLINE_MESSAGE_EDITOR_BOUNDARY_SELECTOR) !== null ||
    value.closest(INLINE_MESSAGE_EDITOR_INTERACTION_SELECTOR) !== null);

const isPointerDownInsideFieldset = (event: PointerEvent, node: HTMLFieldSetElement): boolean => {
  const composedTargets = typeof event.composedPath === "function" ? event.composedPath() : [];
  if (composedTargets.includes(node)) return true;
  if (composedTargets.some(isEditorInteractionElement)) return true;
  if (!isDomElement(event.target)) return false;
  if (node.contains(event.target)) return true;
  return (
    event.target.closest(INLINE_MESSAGE_EDITOR_BOUNDARY_SELECTOR) === node ||
    event.target.closest(INLINE_MESSAGE_EDITOR_INTERACTION_SELECTOR) !== null
  );
};

const isPointerDownInsideEditorBoundary = (event: PointerEvent, fieldset: HTMLFieldSetElement | null): boolean => {
  if (fieldset && isPointerDownInsideFieldset(event, fieldset)) return true;
  const composedTargets = typeof event.composedPath === "function" ? event.composedPath() : [];
  if (composedTargets.some(isEditorInteractionElement)) return true;
  return isEditorInteractionElement(event.target);
};

const isExternalPointerDown = ({
  event,
  isSavingEdit,
  isModalActive,
  isAttachMenuOpen,
  isTextAttachmentEditorDirty,
  fieldset,
}: {
  event: PointerEvent;
  isSavingEdit: boolean;
  isModalActive: boolean;
  isAttachMenuOpen: boolean;
  isTextAttachmentEditorDirty: boolean;
  fieldset: HTMLFieldSetElement | null;
}): boolean => {
  if (isSavingEdit || isModalActive || isAttachMenuOpen || isTextAttachmentEditorDirty) return false;
  if (isPointerDownInsideEditorBoundary(event, fieldset)) return false;
  return true;
};

interface UseMessageEditingLifecycleInput {
  boundaryKey: ChatBoundaryKey;
  messages: readonly Message[];
  editingMessage: Message | null;
  editedContent: string;
  editDraft: MessageEditDraft | null;
  isSavingEdit: boolean;
  isModalActive: boolean;
  editAttachmentActions: DiscardActions;
  editAudioAttachmentActions: DiscardActions;
  editTextAttachmentActions: DiscardActions;
  discardLibraryAttachments: () => void;
  clearAttachmentOrder: () => void;
  invalidateOperation: () => void;
  setEditingMessage: Dispatch<SetStateAction<Message | null>>;
  setEditedContent: Dispatch<SetStateAction<string>>;
  setInitialTextAttachmentEditorKey: Dispatch<SetStateAction<TextAttachmentIdentity | null>>;
  setIsDiscardDialogOpen: Dispatch<SetStateAction<boolean>>;
}

export const useMessageEditingLifecycle = ({
  boundaryKey,
  messages,
  editingMessage,
  editedContent,
  editDraft,
  isSavingEdit,
  isModalActive,
  editAttachmentActions,
  editAudioAttachmentActions,
  editTextAttachmentActions,
  discardLibraryAttachments,
  clearAttachmentOrder,
  invalidateOperation,
  setEditingMessage,
  setEditedContent,
  setInitialTextAttachmentEditorKey,
  setIsDiscardDialogOpen,
}: UseMessageEditingLifecycleInput) => {
  const previousBoundaryRef = useRef(boundaryKey);
  const fieldsetRef = useRef<HTMLFieldSetElement | null>(null);
  const isAttachMenuOpenRef = useRef(false);
  const isTextAttachmentEditorDirtyRef = useRef(false);
  const isModalActiveRef = useLatestRef(isModalActive);
  const discardAttachments = useCallback(() => {
    void editAttachmentActions.discard();
    void editAudioAttachmentActions.discard();
    void editTextAttachmentActions.discard();
    discardLibraryAttachments();
    clearAttachmentOrder();
  }, [
    clearAttachmentOrder,
    discardLibraryAttachments,
    editAttachmentActions,
    editAudioAttachmentActions,
    editTextAttachmentActions,
  ]);
  const markEditOperation = useCallback(() => {
    invalidateOperation();
  }, [invalidateOperation]);
  const handleEditCancel = useCallback(() => {
    markEditOperation();
    setEditingMessage(null);
    setInitialTextAttachmentEditorKey(null);
    setEditedContent("");
    setIsDiscardDialogOpen(false);
    discardAttachments();
  }, [
    discardAttachments,
    markEditOperation,
    setEditedContent,
    setEditingMessage,
    setInitialTextAttachmentEditorKey,
    setIsDiscardDialogOpen,
  ]);
  const confirmDiscard = useCallback(() => {
    handleEditCancel();
  }, [handleEditCancel]);
  const isDirty = useCallback(
    () =>
      Boolean(
        editingMessage &&
          editDraft &&
          isMessageEditDraftDirty(editingMessage, { ...editDraft, textContent: editedContent }),
      ),
    [editingMessage, editedContent, editDraft],
  );
  const cancelEdit = useCallback(() => {
    if (isDirty()) {
      setIsDiscardDialogOpen(true);
    } else {
      handleEditCancel();
    }
  }, [handleEditCancel, isDirty, setIsDiscardDialogOpen]);
  const registerEditFieldset = useCallback((node: HTMLFieldSetElement | null) => {
    fieldsetRef.current = node;
    if (node === null) {
      isAttachMenuOpenRef.current = false;
      isTextAttachmentEditorDirtyRef.current = false;
    }
  }, []);
  const setIsAttachMenuOpen = useCallback((open: boolean) => {
    isAttachMenuOpenRef.current = open;
  }, []);
  const setIsTextAttachmentEditorDirty = useCallback((dirty: boolean) => {
    isTextAttachmentEditorDirtyRef.current = dirty;
  }, []);
  const handleEditContainerBlur = useCallback(
    (event: EditContainerBlurEvent) => {
      if (isSavingEdit) return;
      if (isModalActiveRef.current || isAttachMenuOpenRef.current || isTextAttachmentEditorDirtyRef.current) return;
      const nextTarget = event.relatedTarget instanceof Node ? event.relatedTarget : null;
      if (nextTarget === null) return;
      if (event.currentTarget.contains(nextTarget)) return;
      if (isEditorInteractionElement(nextTarget)) return;
      cancelEdit();
    },
    [cancelEdit, isSavingEdit, isModalActiveRef],
  );
  useEffect(() => {
    if (!editingMessage) return;
    const handlePointerDown = (event: PointerEvent) => {
      const shouldCancel = isExternalPointerDown({
        event,
        isSavingEdit,
        isModalActive: isModalActiveRef.current,
        isAttachMenuOpen: isAttachMenuOpenRef.current,
        isTextAttachmentEditorDirty: isTextAttachmentEditorDirtyRef.current,
        fieldset: fieldsetRef.current,
      });
      if (shouldCancel) cancelEdit();
    };
    document.addEventListener("pointerdown", handlePointerDown, true);
    return () => {
      document.removeEventListener("pointerdown", handlePointerDown, true);
    };
  }, [cancelEdit, editingMessage, isSavingEdit, isModalActiveRef]);
  useEffect(() => {
    if (!editingMessage) {
      isAttachMenuOpenRef.current = false;
      isTextAttachmentEditorDirtyRef.current = false;
    }
  }, [editingMessage]);
  useEffect(() => {
    if (isSavingEdit) return;
    if (editingMessage && !messages.find((message) => message.id === editingMessage.id)) {
      markEditOperation();
      // biome-ignore lint/nursery/useReactCompiler: ending an edit also discards its uploaded attachments, a side effect that cannot run during render
      setEditingMessage(null);
      setInitialTextAttachmentEditorKey(null);
      setEditedContent("");
      discardAttachments();
    }
  }, [
    discardAttachments,
    editingMessage,
    isSavingEdit,
    markEditOperation,
    messages,
    setEditedContent,
    setEditingMessage,
    setInitialTextAttachmentEditorKey,
  ]);
  useEffect(() => {
    if (previousBoundaryRef.current === boundaryKey) return;
    previousBoundaryRef.current = boundaryKey;
    if (!editingMessage) return;
    markEditOperation();
    // biome-ignore lint/nursery/useReactCompiler: ending an edit also discards its uploaded attachments, a side effect that cannot run during render
    setEditingMessage(null);
    setInitialTextAttachmentEditorKey(null);
    setEditedContent("");
    setIsDiscardDialogOpen(false);
    discardAttachments();
  }, [
    boundaryKey,
    discardAttachments,
    editingMessage,
    markEditOperation,
    setEditedContent,
    setEditingMessage,
    setInitialTextAttachmentEditorKey,
    setIsDiscardDialogOpen,
  ]);
  return {
    cancelEdit,
    confirmDiscard,
    handleEditCancel,
    handleEditContainerBlur,
    registerEditFieldset,
    setIsAttachMenuOpen,
    setIsTextAttachmentEditorDirty,
    markEditOperation,
  };
};
