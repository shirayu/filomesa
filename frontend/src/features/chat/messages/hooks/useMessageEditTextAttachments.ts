import { useCallback, useMemo, useState } from "react";
import { v7 as uuidv7 } from "uuid";
import type { AttachmentInputItem } from "@/features/chat/attachments/attachmentIngestion";
import {
  ingestTextAttachmentItems,
  parseEditableTextAttachmentFilename,
  type SaveResult,
  type TextAttachmentIngestionResult,
  type TextAttachmentLimits,
  validateEditedText,
} from "@/features/chat/attachments/textFileIngestion";
import {
  type EditAttachmentOrderEntry,
  type EditPendingTextFile,
  extractTextAttachmentParts,
  getTextAttachmentPartIdentity,
  pendingEditAttachmentKey,
} from "@/features/chat/messages/editing";
import type { TextAttachmentPart } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import { type ClientAttachmentId, createClientAttachmentId } from "@/types/local-ids";
import { parseByteSize, parsePartId, type TextAttachmentIdentity } from "@/types/semantic-types.gen";
import { sumByteSizes } from "@/utils/byteSize";
import type { EditTextAttachmentActions, EditTextAttachmentState } from "./useMessageEditTextAttachments.types";

const textPartSizeBytes = (part: TextAttachmentPart) => parseByteSize(new Blob([part.text]).size);

/**
 * Text-attachment counterpart of useMessageEditAttachments, simplified since
 * there is no upload step: ingested files are immediately "ready to save".
 */
export function useMessageEditTextAttachments(options: {
  limits: TextAttachmentLimits;
  messageText?: string;
  onPendingAdded?: (entries: readonly EditAttachmentOrderEntry[]) => void;
}): {
  state: EditTextAttachmentState;
  actions: EditTextAttachmentActions;
} {
  const { limits, messageText = "", onPendingAdded } = options;
  const [retainedTextAttachmentParts, setRetainedTextAttachmentParts] = useState<TextAttachmentPart[]>([]);
  const [pendingTextFiles, setPendingTextFiles] = useState<EditPendingTextFile[]>([]);

  const begin = useCallback((message: Message) => {
    setRetainedTextAttachmentParts(extractTextAttachmentParts(message));
    setPendingTextFiles([]);
  }, []);

  const ingest = useCallback(
    async (items: readonly AttachmentInputItem[]): Promise<TextAttachmentIngestionResult> => {
      const result = await ingestTextAttachmentItems(
        items,
        {
          currentTotalBytes: sumByteSizes([
            parseByteSize(new Blob([messageText]).size),
            ...retainedTextAttachmentParts.map(textPartSizeBytes),
            ...pendingTextFiles.map((file) => file.sizeBytes),
          ]),
        },
        limits,
        createClientAttachmentId,
      );
      if (result.accepted.length > 0) {
        const pendingItems = result.accepted.map((file) => ({
          clientId: file.clientId,
          name: file.name,
          sizeBytes: file.sizeBytes,
          text: file.text,
        }));
        onPendingAdded?.(
          pendingItems.map(({ clientId }) => ({
            key: pendingEditAttachmentKey("text", clientId),
            kind: "text" as const,
          })),
        );
        setPendingTextFiles((current) => [...current, ...pendingItems]);
      }
      return result;
    },
    [limits, messageText, onPendingAdded, pendingTextFiles, retainedTextAttachmentParts],
  );

  const removeRetained = useCallback((identity: TextAttachmentIdentity) => {
    setRetainedTextAttachmentParts((current) =>
      current.filter((part) => getTextAttachmentPartIdentity(part) !== identity),
    );
  }, []);

  const editRetained = useCallback(
    (identity: TextAttachmentIdentity, newText: string, newFilename: string): SaveResult<TextAttachmentIdentity> => {
      const target = retainedTextAttachmentParts.find((part) => getTextAttachmentPartIdentity(part) === identity);
      if (!target) return { ok: false, reason: "attachment_not_found" };

      const filenameResult = parseEditableTextAttachmentFilename(newFilename);
      if (!filenameResult.ok) return filenameResult;

      const otherFilesTotalBytes = sumByteSizes([
        parseByteSize(new Blob([messageText]).size),
        ...retainedTextAttachmentParts
          .filter((part) => getTextAttachmentPartIdentity(part) !== identity)
          .map(textPartSizeBytes),
        ...pendingTextFiles.map((file) => file.sizeBytes),
      ]);
      const result = validateEditedText(newText, { otherFilesTotalBytes }, limits);
      if (!result.ok) return result;

      const updatedPart: TextAttachmentPart = { ...target, text: newText, filename: filenameResult.filename };
      setRetainedTextAttachmentParts((current) =>
        current.map((part) => (getTextAttachmentPartIdentity(part) === identity ? updatedPart : part)),
      );
      // id-based identity is unaffected by a filename change; the `filename:`
      // fallback (id-less parts) shifts to the new filename, so the caller
      // must use this returned identity for any subsequent save.
      return { ok: true, identity: getTextAttachmentPartIdentity(updatedPart) };
    },
    [limits, messageText, pendingTextFiles, retainedTextAttachmentParts],
  );

  const removePending = useCallback((clientId: ClientAttachmentId) => {
    setPendingTextFiles((current) => current.filter((file) => file.clientId !== clientId));
  }, []);

  const editPending = useCallback(
    (clientId: ClientAttachmentId, newText: string, newFilename: string): SaveResult => {
      const target = pendingTextFiles.find((file) => file.clientId === clientId);
      if (!target) return { ok: false, reason: "attachment_not_found" };

      const filenameResult = parseEditableTextAttachmentFilename(newFilename);
      if (!filenameResult.ok) return filenameResult;

      const otherFilesTotalBytes = sumByteSizes([
        parseByteSize(new Blob([messageText]).size),
        ...retainedTextAttachmentParts.map(textPartSizeBytes),
        ...pendingTextFiles.filter((file) => file.clientId !== clientId).map((file) => file.sizeBytes),
      ]);
      const result = validateEditedText(newText, { otherFilesTotalBytes }, limits);
      if (!result.ok) return result;

      setPendingTextFiles((current) =>
        current.map((file) =>
          file.clientId === clientId
            ? {
                ...file,
                text: newText,
                name: filenameResult.filename,
                sizeBytes: parseByteSize(new Blob([newText]).size),
              }
            : file,
        ),
      );
      return { ok: true, identity: clientId };
    },
    [limits, messageText, pendingTextFiles, retainedTextAttachmentParts],
  );

  const buildTextAttachmentParts = useCallback(
    (): TextAttachmentPart[] => [
      ...retainedTextAttachmentParts,
      ...pendingTextFiles.map((file) => ({
        id: parsePartId(uuidv7()),
        type: "text_attachment" as const,
        filename: file.name,
        text: file.text,
      })),
    ],
    [pendingTextFiles, retainedTextAttachmentParts],
  );

  const saveSucceeded = useCallback(() => {
    setPendingTextFiles([]);
  }, []);

  const discard = useCallback(() => {
    setRetainedTextAttachmentParts([]);
    setPendingTextFiles([]);
  }, []);

  const knownTotalBytes = sumByteSizes([
    parseByteSize(new Blob([messageText]).size),
    ...retainedTextAttachmentParts.map(textPartSizeBytes),
    ...pendingTextFiles.map((file) => file.sizeBytes),
  ]);
  const exceedsLimit = knownTotalBytes > limits.messageMaxBytes;
  const canSave = !exceedsLimit;

  const actions = useMemo(
    () => ({
      begin,
      ingest,
      removeRetained,
      removePending,
      editRetained,
      editPending,
      buildTextAttachmentParts,
      saveSucceeded,
      discard,
    }),
    [
      begin,
      ingest,
      removeRetained,
      removePending,
      editRetained,
      editPending,
      buildTextAttachmentParts,
      saveSucceeded,
      discard,
    ],
  );

  return {
    state: useMemo(
      () => ({
        retainedTextAttachmentParts,
        pendingTextFiles,
        knownTotalBytes,
        exceedsLimit,
        canSave,
      }),
      [canSave, exceedsLimit, knownTotalBytes, pendingTextFiles, retainedTextAttachmentParts],
    ),
    actions,
  };
}
