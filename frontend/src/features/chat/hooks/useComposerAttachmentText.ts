import { useCallback, useMemo } from "react";
import type { AttachmentInputItem } from "@/features/chat/attachments/attachmentIngestion";
import type { TextAttachmentLimits } from "@/features/chat/attachments/textFileIngestion";
import {
  buildTextAttachmentParts,
  ingestRawTextAttachment,
  ingestTextAttachmentItems,
  parseEditableTextAttachmentFilename,
  type SaveResult,
  validateEditedText,
} from "@/features/chat/attachments/textFileIngestion";
import type { TextAttachmentPart } from "@/types/api/types.gen";
import { type ClientAttachmentId, createClientAttachmentId } from "@/types/local-ids";
import { parseByteSize } from "@/types/semantic-types.gen";
import { sumByteSizes } from "@/utils/byteSize";
import type { ComposerAttachment } from "./useComposerAttachments.types";

type AttachmentStateRef = { current: ComposerAttachment[] };
type UpdateAttachments = (update: (current: ComposerAttachment[]) => ComposerAttachment[]) => void;
type TextEntry = Extract<ComposerAttachment, { kind: "text" }>;

const textEntries = (attachments: readonly ComposerAttachment[]): TextEntry[] =>
  attachments.filter((attachment): attachment is TextEntry => attachment.kind === "text");

export interface UseComposerAttachmentTextOptions {
  attachmentsRef: AttachmentStateRef;
  attachments: ComposerAttachment[];
  updateAttachments: UpdateAttachments;
  textLimits: TextAttachmentLimits;
  messageText: string;
}

export function useComposerAttachmentText({
  attachmentsRef,
  attachments,
  updateAttachments,
  textLimits,
  messageText,
}: UseComposerAttachmentTextOptions) {
  const attachedTextFiles = useMemo(() => textEntries(attachments).map((entry) => entry.item), [attachments]);

  const ingestTextFiles = useCallback(
    async (items: readonly AttachmentInputItem[]) => {
      const current = textEntries(attachmentsRef.current).map((entry) => entry.item);
      const result = await ingestTextAttachmentItems(
        items,
        {
          currentTotalBytes: sumByteSizes([
            parseByteSize(new Blob([messageText]).size),
            ...current.map((file) => file.sizeBytes),
          ]),
        },
        textLimits,
        createClientAttachmentId,
      );
      if (result.accepted.length > 0) {
        updateAttachments((previous) => [
          ...previous,
          ...result.accepted.map((item) => ({ kind: "text" as const, clientId: item.clientId, item })),
        ]);
      }
      return result;
    },
    [attachmentsRef, messageText, textLimits, updateAttachments],
  );

  const attachText = useCallback(
    (text: string) => {
      const current = textEntries(attachmentsRef.current).map((entry) => entry.item);
      const result = ingestRawTextAttachment(
        text,
        {
          currentTotalBytes: sumByteSizes([
            parseByteSize(new Blob([messageText]).size),
            ...current.map((file) => file.sizeBytes),
          ]),
        },
        textLimits,
        createClientAttachmentId,
      );
      if (result.accepted.length > 0) {
        updateAttachments((previous) => [
          ...previous,
          ...result.accepted.map((item) => ({ kind: "text" as const, clientId: item.clientId, item })),
        ]);
      }
      return result;
    },
    [attachmentsRef, messageText, textLimits, updateAttachments],
  );

  const removeTextFile = useCallback(
    (clientId: ClientAttachmentId) =>
      updateAttachments((previous) => previous.filter((entry) => entry.clientId !== clientId)),
    [updateAttachments],
  );

  const restoreTextFile = useCallback(
    (clientId: ClientAttachmentId) => {
      const target = textEntries(attachmentsRef.current).find((entry) => entry.clientId === clientId)?.item ?? null;
      if (target) removeTextFile(clientId);
      return target;
    },
    [attachmentsRef, removeTextFile],
  );

  const editTextFile = useCallback(
    (clientId: ClientAttachmentId, newText: string, newFilename: string): SaveResult => {
      const current = textEntries(attachmentsRef.current).map((entry) => entry.item);
      const target = current.find((file) => file.clientId === clientId);
      if (!target) return { ok: false, reason: "attachment_not_found" };
      const filenameResult = parseEditableTextAttachmentFilename(newFilename);
      if (!filenameResult.ok) return filenameResult;
      const otherFilesTotalBytes = sumByteSizes([
        parseByteSize(new Blob([messageText]).size),
        ...current.filter((file) => file.clientId !== clientId).map((file) => file.sizeBytes),
      ]);
      const result = validateEditedText(newText, { otherFilesTotalBytes }, textLimits);
      if (!result.ok) return result;
      updateAttachments((previous) =>
        previous.map((entry) =>
          entry.kind === "text" && entry.clientId === clientId
            ? {
                ...entry,
                item: {
                  ...entry.item,
                  text: newText,
                  name: filenameResult.filename,
                  sizeBytes: parseByteSize(new Blob([newText]).size),
                },
              }
            : entry,
        ),
      );
      return { ok: true, identity: clientId };
    },
    [attachmentsRef, messageText, textLimits, updateAttachments],
  );

  const textParts = useMemo(
    (): TextAttachmentPart[] => buildTextAttachmentParts(attachedTextFiles),
    [attachedTextFiles],
  );

  return { attachedTextFiles, textParts, ingestTextFiles, attachText, removeTextFile, restoreTextFile, editTextFile };
}
