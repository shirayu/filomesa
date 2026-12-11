import { useCallback, useMemo } from "react";
import type { IngestionFeedbackResult } from "@/features/chat/attachments/useAttachmentIngestionFeedback";
import type { EditAttachmentOrderEntry } from "@/features/chat/messages/editing";
import { pendingEditAttachmentKey } from "@/features/chat/messages/editing";
import type { useMessageEditAttachments } from "./useMessageEditAttachments";
import type { useMessageEditAudioAttachments } from "./useMessageEditAudioAttachments";
import type { useMessageEditTextAttachments } from "./useMessageEditTextAttachments";

type EditAttachments = ReturnType<typeof useMessageEditAttachments>;
type EditAudioAttachments = ReturnType<typeof useMessageEditAudioAttachments>;
type EditTextAttachments = ReturnType<typeof useMessageEditTextAttachments>;

type UseMessageEditingAttachmentActionsProps = {
  editAttachments: EditAttachments;
  editAudioAttachments: EditAudioAttachments;
  editTextAttachments: EditTextAttachments;
  reportIngestion: (result: IngestionFeedbackResult) => void;
  removeEditAttachmentOrder: (key: EditAttachmentOrderEntry["key"]) => void;
  replaceEditAttachmentOrder: (
    previousKey: EditAttachmentOrderEntry["key"],
    nextKey: EditAttachmentOrderEntry["key"],
  ) => void;
};

export function useMessageEditingAttachmentActions({
  editAttachments,
  editAudioAttachments,
  editTextAttachments,
  reportIngestion,
  removeEditAttachmentOrder,
  replaceEditAttachmentOrder,
}: UseMessageEditingAttachmentActionsProps) {
  const ingestEditAttachments = useCallback(
    async (items: Parameters<typeof editAttachments.actions.ingest>[0]) => {
      const result = await editAttachments.actions.ingest(items);
      reportIngestion(result);
      return result;
    },
    [editAttachments.actions, reportIngestion],
  );
  const ingestEditAudioAttachments = useCallback(
    async (items: Parameters<typeof editAudioAttachments.actions.ingest>[0]) => {
      const result = await editAudioAttachments.actions.ingest(items);
      reportIngestion(result);
      return result;
    },
    [editAudioAttachments.actions, reportIngestion],
  );
  const ingestEditTextAttachments = useCallback(
    async (items: Parameters<typeof editTextAttachments.actions.ingest>[0]) => {
      const result = await editTextAttachments.actions.ingest(items);
      reportIngestion(result);
      return result;
    },
    [editTextAttachments.actions, reportIngestion],
  );
  const editAttachmentActions = useMemo(
    () => ({
      ...editAttachments.actions,
      ingest: ingestEditAttachments,
      removeRetained: (identity: Parameters<typeof editAttachments.actions.removeRetained>[0]) => {
        editAttachments.actions.removeRetained(identity);
        removeEditAttachmentOrder(`source:image:${identity}`);
      },
      removePending: (clientId: Parameters<typeof editAttachments.actions.removePending>[0]) => {
        editAttachments.actions.removePending(clientId);
        removeEditAttachmentOrder(pendingEditAttachmentKey("image", clientId));
      },
    }),
    [editAttachments.actions, ingestEditAttachments, removeEditAttachmentOrder],
  );
  const editAudioAttachmentActions = useMemo(
    () => ({
      ...editAudioAttachments.actions,
      ingest: ingestEditAudioAttachments,
      removeRetained: (identity: Parameters<typeof editAudioAttachments.actions.removeRetained>[0]) => {
        editAudioAttachments.actions.removeRetained(identity);
        removeEditAttachmentOrder(`source:audio:${identity}`);
      },
      removePending: (clientId: Parameters<typeof editAudioAttachments.actions.removePending>[0]) => {
        editAudioAttachments.actions.removePending(clientId);
        removeEditAttachmentOrder(pendingEditAttachmentKey("audio", clientId));
      },
    }),
    [editAudioAttachments.actions, ingestEditAudioAttachments, removeEditAttachmentOrder],
  );
  const editTextAttachmentActions = useMemo(
    () => ({
      ...editTextAttachments.actions,
      ingest: ingestEditTextAttachments,
      editRetained: (
        identity: Parameters<typeof editTextAttachments.actions.editRetained>[0],
        newText: string,
        newFilename: string,
      ) => {
        const result = editTextAttachments.actions.editRetained(identity, newText, newFilename);
        if (result.ok && result.identity !== identity) {
          replaceEditAttachmentOrder(`source:text:${identity}`, `source:text:${result.identity}`);
        }
        return result;
      },
      removeRetained: (identity: Parameters<typeof editTextAttachments.actions.removeRetained>[0]) => {
        editTextAttachments.actions.removeRetained(identity);
        removeEditAttachmentOrder(`source:text:${identity}`);
      },
      removePending: (clientId: Parameters<typeof editTextAttachments.actions.removePending>[0]) => {
        editTextAttachments.actions.removePending(clientId);
        removeEditAttachmentOrder(pendingEditAttachmentKey("text", clientId));
      },
    }),
    [editTextAttachments.actions, ingestEditTextAttachments, removeEditAttachmentOrder, replaceEditAttachmentOrder],
  );

  return { editAttachmentActions, editAudioAttachmentActions, editTextAttachmentActions };
}
