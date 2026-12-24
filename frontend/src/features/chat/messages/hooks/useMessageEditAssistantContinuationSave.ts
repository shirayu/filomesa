import { useCallback } from "react";
import { selectAssistantEditContinuationCarriedMessageIds } from "@/features/chat/hooks/selectors/chatSelectors";
import type { EditAttachmentOrderEntry, EditLibraryAttachment } from "@/features/chat/messages/editing";
import {
  createSourceEditAttachmentOrder,
  createSourceEditOrderedAttachments,
  extractAudioParts,
  extractImageParts,
  extractTextAttachmentParts,
  haveSameAudioParts,
  haveSameImageParts,
  haveSameTextAttachmentParts,
} from "@/features/chat/messages/editing";
import { MESSAGE_ROLE } from "@/types/api/contracts.gen";
import type { Message } from "@/types/chat";
import type { MessageId } from "@/types/semantic-types.gen";
import type { useMessageEditAttachments } from "./useMessageEditAttachments";
import type { useMessageEditAudioAttachments } from "./useMessageEditAudioAttachments";
import type { UseMessageEditingProps } from "./useMessageEditing.types";
import type { MessageEditOperation } from "./useMessageEditSaveActions.types";
import type { useMessageEditTextAttachments } from "./useMessageEditTextAttachments";

const buildSavedAssistantContinuationSource = (
  source: Message,
  savedMessageId: MessageId,
  editedContent: string,
  editAttachments: ReturnType<typeof useMessageEditAttachments>,
  editAudioAttachments: ReturnType<typeof useMessageEditAudioAttachments>,
  editTextAttachments: ReturnType<typeof useMessageEditTextAttachments>,
): Message => ({
  id: savedMessageId,
  role: MESSAGE_ROLE.ASSISTANT,
  session_id: source.session_id ?? null,
  user_id: source.user_id ?? null,
  parent_chat_message_id: source.parent_chat_message_id ?? null,
  parts: [
    { type: "text", text: editedContent },
    ...editAttachments.state.retainedImageParts,
    ...editAudioAttachments.state.retainedAudioParts,
    ...editTextAttachments.state.retainedTextAttachmentParts,
  ],
  edited_source_message_id: source.id ?? null,
  continuation_source_message_id: source.continuation_source_message_id ?? null,
  created_at: source.created_at ?? new Date().toISOString(),
  generation_request: source.generation_request,
  generation_result: source.generation_result,
  generation_telemetry: source.generation_telemetry,
  isStreaming: false,
});

type UseMessageEditAssistantContinuationSavePersistence = {
  messages: Message[];
  onEditMessage: UseMessageEditingProps["onEditMessage"];
  onContinue: UseMessageEditingProps["onContinue"];
};

type UseMessageEditAssistantContinuationSaveProjection = {
  beginAssistantEditContinuationProjection: UseMessageEditingProps["beginAssistantEditContinuationProjection"];
  clearAssistantEditContinuationProjection: UseMessageEditingProps["clearAssistantEditContinuationProjection"];
};

type UseMessageEditAssistantContinuationSaveAttachments = {
  editAttachments: ReturnType<typeof useMessageEditAttachments>;
  editAudioAttachments: ReturnType<typeof useMessageEditAudioAttachments>;
  editTextAttachments: ReturnType<typeof useMessageEditTextAttachments>;
};

type UseMessageEditAssistantContinuationSaveOperation = {
  beginOperation: () => MessageEditOperation | null;
  isCurrentOperation: (operation: MessageEditOperation) => boolean;
  finishOperation: (token: symbol) => void;
};

type UseMessageEditAssistantContinuationSaveEditor = {
  closeEditor: (afterSave?: () => void) => void;
};

type UseMessageEditAssistantContinuationSaveProps = {
  context: {
    attachmentOrder: readonly EditAttachmentOrderEntry[];
    libraryAttachments: readonly EditLibraryAttachment[];
  };
  persistence: UseMessageEditAssistantContinuationSavePersistence;
  projection: UseMessageEditAssistantContinuationSaveProjection;
  attachments: UseMessageEditAssistantContinuationSaveAttachments;
  operation: UseMessageEditAssistantContinuationSaveOperation;
  editor: UseMessageEditAssistantContinuationSaveEditor;
};

const hasAssistantAttachmentChanges = (
  editingMessage: Message,
  editAttachments: ReturnType<typeof useMessageEditAttachments>,
  editAudioAttachments: ReturnType<typeof useMessageEditAudioAttachments>,
  editTextAttachments: ReturnType<typeof useMessageEditTextAttachments>,
  attachmentOrder: readonly EditAttachmentOrderEntry[],
  libraryAttachments: readonly EditLibraryAttachment[],
): boolean =>
  editAttachments.state.pendingImages.length > 0 ||
  !haveSameImageParts(extractImageParts(editingMessage), editAttachments.state.retainedImageParts) ||
  editAudioAttachments.state.pendingAudios.length > 0 ||
  !haveSameAudioParts(extractAudioParts(editingMessage), editAudioAttachments.state.retainedAudioParts) ||
  editTextAttachments.state.pendingTextFiles.length > 0 ||
  !haveSameTextAttachmentParts(
    extractTextAttachmentParts(editingMessage),
    editTextAttachments.state.retainedTextAttachmentParts,
  ) ||
  libraryAttachments.length > 0 ||
  attachmentOrder.length !== createSourceEditAttachmentOrder(editingMessage).length ||
  attachmentOrder.some((entry, index) => entry.key !== createSourceEditAttachmentOrder(editingMessage)[index]?.key);

/** Owns the assistant-role "save and continue" branch of message edit save, split out of
 * useMessageEditSaveActions purely by size. */
export function useMessageEditAssistantContinuationSave({
  context,
  persistence,
  projection,
  attachments,
  operation: operationOps,
  editor,
}: UseMessageEditAssistantContinuationSaveProps) {
  const { attachmentOrder, libraryAttachments } = context;
  const { messages, onEditMessage, onContinue } = persistence;
  const { beginAssistantEditContinuationProjection, clearAssistantEditContinuationProjection } = projection;
  const { editAttachments, editAudioAttachments, editTextAttachments } = attachments;
  const { beginOperation, isCurrentOperation, finishOperation } = operationOps;
  const { closeEditor } = editor;
  const saveFailedAttachments = useCallback(
    async (operation: MessageEditOperation) => {
      await editAttachments.actions.saveFailed(operation.attachmentGeneration);
      await editAudioAttachments.actions.saveFailed(operation.audioAttachmentGeneration);
    },
    [editAttachments.actions, editAudioAttachments.actions],
  );

  const runContinuation = useCallback(
    async (
      operation: MessageEditOperation,
      editingMessage: Message,
      editedContent: string,
      sourceMessageId: MessageId,
      saved: boolean,
    ) => {
      const carriedMessageIds = selectAssistantEditContinuationCarriedMessageIds(messages, operation.messageId);
      const sourceMessage = saved
        ? buildSavedAssistantContinuationSource(
            editingMessage,
            sourceMessageId,
            editedContent,
            editAttachments,
            editAudioAttachments,
            editTextAttachments,
          )
        : editingMessage;
      beginAssistantEditContinuationProjection?.({
        operationToken: operation.token,
        boundaryKey: operation.boundaryKey,
        sourceMessageId: operation.messageId,
        editedMessageId: sourceMessageId,
        carriedMessageIds,
      });
      await onContinue?.({
        messageId: sourceMessageId,
        sourceMessage,
        editedContent: undefined,
        deleteSourceAfterContinue: false,
        signal: operation.abortController.signal,
        assistantEditContinuationProjectionToken: operation.token,
      });
      clearAssistantEditContinuationProjection?.(operation.token);
      if (!isCurrentOperation(operation)) return;
      editAttachments.actions.saveSucceeded(operation.attachmentGeneration);
      editAudioAttachments.actions.saveSucceeded(operation.audioAttachmentGeneration);
      editTextAttachments.actions.saveSucceeded();
      closeEditor();
    },
    [
      messages,
      editAttachments,
      editAudioAttachments,
      editTextAttachments,
      beginAssistantEditContinuationProjection,
      clearAssistantEditContinuationProjection,
      closeEditor,
      isCurrentOperation,
      onContinue,
    ],
  );

  const runSaveThenContinue = useCallback(
    async (operation: MessageEditOperation, editingMessage: Message, editedContent: string) => {
      const result = await onEditMessage({
        source: editingMessage,
        textContent: editedContent,
        imageParts: editAttachments.state.retainedImageParts,
        audioParts: editAudioAttachments.state.retainedAudioParts,
        textAttachmentParts: editTextAttachments.state.retainedTextAttachmentParts,
        attachmentOrder: createSourceEditAttachmentOrder(editingMessage),
        ...(createSourceEditOrderedAttachments(editingMessage).length > 0
          ? { orderedAttachments: createSourceEditOrderedAttachments(editingMessage) }
          : {}),
        action: "save",
        boundaryKey: operation.boundaryKey,
      });
      if (!isCurrentOperation(operation)) return;
      const sourceMessageId =
        result?.status === "saved" ? result.messageId : result?.status === "unchanged" ? operation.messageId : null;
      if (!sourceMessageId) {
        clearAssistantEditContinuationProjection?.(operation.token);
        if (result?.status === "failed") await saveFailedAttachments(operation);
        return;
      }
      await runContinuation(operation, editingMessage, editedContent, sourceMessageId, result?.status === "saved");
    },
    [
      clearAssistantEditContinuationProjection,
      editAttachments.state,
      editAudioAttachments.state,
      editTextAttachments.state,
      isCurrentOperation,
      onEditMessage,
      runContinuation,
      saveFailedAttachments,
    ],
  );

  const saveAssistantEditAndContinue = useCallback(
    async (editingMessage: Message, editedContent: string) => {
      if (!editingMessage.id || !onContinue) return;
      if (
        hasAssistantAttachmentChanges(
          editingMessage,
          editAttachments,
          editAudioAttachments,
          editTextAttachments,
          attachmentOrder,
          libraryAttachments,
        )
      )
        return;
      const operation = beginOperation();
      if (!operation) return;
      try {
        await runSaveThenContinue(operation, editingMessage, editedContent);
      } catch (error) {
        clearAssistantEditContinuationProjection?.(operation.token);
        if (!isCurrentOperation(operation)) return;
        await saveFailedAttachments(operation);
        throw error;
      } finally {
        finishOperation(operation.token);
      }
    },
    [
      beginOperation,
      clearAssistantEditContinuationProjection,
      editAttachments,
      editAudioAttachments,
      editTextAttachments,
      attachmentOrder,
      libraryAttachments,
      // biome-ignore lint/nursery/useReactCompiler: Biome 2.6.11 misreads the dependencies of a callback that contains try/finally
      finishOperation,
      isCurrentOperation,
      onContinue,
      runSaveThenContinue,
      saveFailedAttachments,
    ],
  );

  return { saveAssistantEditAndContinue };
}
