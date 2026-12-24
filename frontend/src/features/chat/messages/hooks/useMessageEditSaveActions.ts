import { useCallback, useRef, useState } from "react";
import {
  type EditAttachmentOrderEntry,
  type EditAttachmentPart,
  type EditLibraryAttachment,
  type EditMessageCommand,
  libraryEditAttachmentKey,
  pendingEditAttachmentKey,
  resolveEditAttachmentOrder,
} from "@/features/chat/messages/editing";
import type { ChatBoundaryKey } from "@/features/chat/shared/chatBoundaryKey";
import { MESSAGE_ROLE } from "@/types/api/contracts.gen";
import type { TextAttachmentPart } from "@/types/api/types.gen";
import type { Message, RenderableImagePart, RenderableInputAudioPart } from "@/types/chat";
import { useMessageEditAssistantContinuationSave } from "./useMessageEditAssistantContinuationSave";
import type { useMessageEditAttachments } from "./useMessageEditAttachments";
import type { useMessageEditAudioAttachments } from "./useMessageEditAudioAttachments";
import type { UseMessageEditingProps } from "./useMessageEditing.types";
import type { MessageEditOperation } from "./useMessageEditSaveActions.types";
import type { useMessageEditTextAttachments } from "./useMessageEditTextAttachments";

type UseMessageEditSaveContext = {
  messages: Message[];
  editingMessage: Message | null;
  editedContent: string;
  boundaryKey: ChatBoundaryKey;
  attachmentOrder: readonly EditAttachmentOrderEntry[];
  libraryAttachments: readonly EditLibraryAttachment[];
};

type UseMessageEditPersistence = {
  onEditMessage: UseMessageEditingProps["onEditMessage"];
  onContinue: UseMessageEditingProps["onContinue"];
};

type UseMessageEditProjection = {
  beginAssistantEditContinuationProjection: UseMessageEditingProps["beginAssistantEditContinuationProjection"];
  clearAssistantEditContinuationProjection: UseMessageEditingProps["clearAssistantEditContinuationProjection"];
};

type UseMessageEditAttachmentPersistence = {
  editAttachments: ReturnType<typeof useMessageEditAttachments>;
  editAudioAttachments: ReturnType<typeof useMessageEditAudioAttachments>;
  editTextAttachments: ReturnType<typeof useMessageEditTextAttachments>;
};

type UseMessageEditEditorLifecycle = {
  closeEditor: (afterSave?: () => void) => void;
};

type UseMessageEditSaveActionsProps = {
  context: UseMessageEditSaveContext;
  persistence: UseMessageEditPersistence;
  projection: UseMessageEditProjection;
  attachments: UseMessageEditAttachmentPersistence;
  editor: UseMessageEditEditorLifecycle;
};

export function useMessageEditSaveActions({
  context,
  persistence,
  projection,
  attachments,
  editor,
}: UseMessageEditSaveActionsProps) {
  const { messages, editingMessage, editedContent, boundaryKey, attachmentOrder } = context;
  const { onEditMessage, onContinue } = persistence;
  const { beginAssistantEditContinuationProjection, clearAssistantEditContinuationProjection } = projection;
  const { editAttachments, editAudioAttachments, editTextAttachments } = attachments;
  const { closeEditor } = editor;
  const [isSavingEdit, setIsSavingEdit] = useState(false);
  const activeOperationRef = useRef<MessageEditOperation | null>(null);

  const editingMessageId = editingMessage?.id;
  const attachmentActions = editAttachments.actions;
  const audioAttachmentActions = editAudioAttachments.actions;
  const beginOperation = useCallback((): MessageEditOperation | null => {
    if (!editingMessageId || activeOperationRef.current) return null;
    const operation = {
      token: Symbol("message-edit-operation"),
      boundaryKey,
      messageId: editingMessageId,
      attachmentGeneration: attachmentActions.getGeneration(),
      audioAttachmentGeneration: audioAttachmentActions.getGeneration(),
      abortController: new AbortController(),
    };
    activeOperationRef.current = operation;
    setIsSavingEdit(true);
    return operation;
  }, [boundaryKey, attachmentActions, audioAttachmentActions, editingMessageId]);

  const isCurrentOperation = useCallback((operation: MessageEditOperation): boolean => {
    const current = activeOperationRef.current;
    return (
      current?.token === operation.token &&
      current.boundaryKey === operation.boundaryKey &&
      current.messageId === operation.messageId &&
      !operation.abortController.signal.aborted
    );
  }, []);

  const finishOperation = useCallback((token: symbol) => {
    if (activeOperationRef.current?.token !== token) return;
    activeOperationRef.current = null;
    setIsSavingEdit(false);
  }, []);

  const invalidateOperation = useCallback(() => {
    const current = activeOperationRef.current;
    if (!current) return;
    activeOperationRef.current = null;
    current.abortController.abort();
    clearAssistantEditContinuationProjection?.(current.token);
    setIsSavingEdit(false);
  }, [clearAssistantEditContinuationProjection]);

  const saveWithAction = useCallback(
    // biome-ignore lint/complexity/noExcessiveCognitiveComplexity: every awaited edit side effect requires an operation identity checkpoint
    async (action: EditMessageCommand["action"], options?: { keepDescendants?: boolean }) => {
      if (!editingMessage) return;
      const operation = beginOperation();
      if (!operation) return;
      try {
        const imageParts = await editAttachments.actions.buildImageParts();
        if (!imageParts || !isCurrentOperation(operation)) return;
        const audioParts = await editAudioAttachments.actions.buildAudioParts();
        if (!audioParts || !isCurrentOperation(operation)) return;
        const textAttachmentParts = editTextAttachments.actions.buildTextAttachmentParts();
        const retainedImageParts = editAttachments.state.retainedImageParts;
        const pendingImages = editAttachments.state.pendingImages;
        const retainedAudioParts = editAudioAttachments.state.retainedAudioParts;
        const pendingAudios = editAudioAttachments.state.pendingAudios;
        const retainedTextAttachmentParts = editTextAttachments.state.retainedTextAttachmentParts;
        const pendingTextFiles = editTextAttachments.state.pendingTextFiles;
        const imageAdditionParts = new Map<string, RenderableImagePart>();
        const imagePendingParts = imageParts.slice(retainedImageParts.length);
        pendingImages.forEach((pending, index) => {
          const part = imagePendingParts[index];
          if (part) imageAdditionParts.set(pendingEditAttachmentKey("image", pending.clientId), part);
        });
        context.libraryAttachments
          .filter((attachment) => attachment.kind === "image")
          .forEach((attachment) => {
            if (attachment.part.type === "image")
              imageAdditionParts.set(libraryEditAttachmentKey("image", attachment.clientId), attachment.part);
          });
        const audioAdditionParts = new Map<string, RenderableInputAudioPart>();
        const audioPendingParts = audioParts.slice(retainedAudioParts.length);
        pendingAudios.forEach((pending, index) => {
          const part = audioPendingParts[index];
          if (part) audioAdditionParts.set(pendingEditAttachmentKey("audio", pending.clientId), part);
        });
        context.libraryAttachments
          .filter((attachment) => attachment.kind === "audio")
          .forEach((attachment) => {
            if (attachment.part.type === "input_audio")
              audioAdditionParts.set(libraryEditAttachmentKey("audio", attachment.clientId), attachment.part);
          });
        const textAdditionParts = new Map<string, TextAttachmentPart>();
        const textPendingParts = textAttachmentParts.slice(retainedTextAttachmentParts.length);
        pendingTextFiles.forEach((pending, index) => {
          const part = textPendingParts[index];
          if (part) textAdditionParts.set(pendingEditAttachmentKey("text", pending.clientId), part);
        });
        const additionsByKey = new Map<string, EditAttachmentPart>();
        imageAdditionParts.forEach((part, key) => {
          additionsByKey.set(key, part);
        });
        audioAdditionParts.forEach((part, key) => {
          additionsByKey.set(key, part);
        });
        textAdditionParts.forEach((part, key) => {
          additionsByKey.set(key, part);
        });
        const orderedAttachments = resolveEditAttachmentOrder(
          attachmentOrder,
          [...retainedImageParts, ...retainedAudioParts, ...retainedTextAttachmentParts],
          additionsByKey,
        );
        const orderedImageParts = orderedAttachments.flatMap((entry) =>
          entry.kind === "image" && entry.part.type === "image" ? [entry.part] : [],
        );
        const orderedAudioParts = orderedAttachments.flatMap((entry) =>
          entry.kind === "audio" && entry.part.type === "input_audio" ? [entry.part] : [],
        );
        const orderedTextParts = orderedAttachments.flatMap((entry) =>
          entry.kind === "text" && entry.part.type === "text_attachment" ? [entry.part] : [],
        );
        const result = await onEditMessage({
          source: editingMessage,
          textContent: editedContent,
          imageParts: orderedImageParts,
          audioParts: orderedAudioParts,
          textAttachmentParts: orderedTextParts,
          attachmentOrder,
          ...(orderedAttachments.length > 0 ? { orderedAttachments } : {}),
          action,
          ...(options?.keepDescendants ? { keepDescendants: true } : {}),
          boundaryKey: operation.boundaryKey,
        });
        if (!isCurrentOperation(operation)) return;
        const didSave =
          result?.status === "saved" ||
          result?.status === "unchanged" ||
          (action === "save-and-submit" && result?.status === "saved-and-submitted");
        if (didSave) {
          editAttachments.actions.saveSucceeded(operation.attachmentGeneration);
          editAudioAttachments.actions.saveSucceeded(operation.audioAttachmentGeneration);
          editTextAttachments.actions.saveSucceeded();
          closeEditor(
            result?.status === "saved" || result?.status === "saved-and-submitted" ? result.afterSave : undefined,
          );
        } else if (result?.status === "failed") {
          await editAttachments.actions.saveFailed(operation.attachmentGeneration);
          await editAudioAttachments.actions.saveFailed(operation.audioAttachmentGeneration);
        }
      } catch (error) {
        if (!isCurrentOperation(operation)) return;
        await editAttachments.actions.saveFailed(operation.attachmentGeneration);
        await editAudioAttachments.actions.saveFailed(operation.audioAttachmentGeneration);
        throw error;
      } finally {
        finishOperation(operation.token);
      }
    },
    [
      beginOperation,
      closeEditor,
      editAttachments.actions,
      editAudioAttachments.actions,
      editTextAttachments.actions,
      editedContent,
      editingMessage,
      // biome-ignore lint/nursery/useReactCompiler: Biome 2.6.11 misreads the dependencies of a callback that contains try/finally
      finishOperation,
      isCurrentOperation,
      onEditMessage,
      attachmentOrder,
      context.libraryAttachments,
      editAttachments.state.pendingImages,
      editAttachments.state.retainedImageParts,
      editAudioAttachments.state.pendingAudios,
      editAudioAttachments.state.retainedAudioParts,
      editTextAttachments.state.pendingTextFiles,
      editTextAttachments.state.retainedTextAttachmentParts,
    ],
  );

  const saveEdit = useCallback(async () => {
    await saveWithAction("save");
  }, [saveWithAction]);

  const saveEditWithDescendants = useCallback(async () => {
    await saveWithAction("save", { keepDescendants: true });
  }, [saveWithAction]);

  const { saveAssistantEditAndContinue } = useMessageEditAssistantContinuationSave({
    context: { attachmentOrder, libraryAttachments: context.libraryAttachments },
    persistence: { messages, onEditMessage, onContinue },
    projection: { beginAssistantEditContinuationProjection, clearAssistantEditContinuationProjection },
    attachments: { editAttachments, editAudioAttachments, editTextAttachments },
    operation: { beginOperation, isCurrentOperation, finishOperation },
    editor: { closeEditor },
  });

  const saveEditAndSubmit = useCallback(async () => {
    if (!editingMessage?.id) return;
    if (editingMessage.role === MESSAGE_ROLE.ASSISTANT && onContinue) {
      await saveAssistantEditAndContinue(editingMessage, editedContent);
      return;
    }
    if (editingMessage.role === MESSAGE_ROLE.USER) {
      await saveWithAction("save-and-submit");
    }
  }, [editingMessage, editedContent, onContinue, saveAssistantEditAndContinue, saveWithAction]);

  return {
    isSavingEdit,
    invalidateOperation,
    saveEdit,
    saveEditWithDescendants,
    saveEditAndSubmit,
  };
}
