import { useCallback, useRef, useState } from "react";
import type { AttachmentInputItem } from "@/features/chat/attachments/attachmentIngestion";
import {
  type AttachedTextFile,
  buildTextAttachmentParts,
  ingestRawTextAttachment,
  ingestTextAttachmentItems,
  parseEditableTextAttachmentFilename,
  type SaveResult,
  type TextAttachmentIngestionResult,
  type TextAttachmentLimits,
  validateEditedText,
} from "@/features/chat/attachments/textFileIngestion";
import type { TextAttachmentPart } from "@/types/api/types.gen";
import { type ClientAttachmentId, createClientAttachmentId } from "@/types/local-ids";
import type { ByteSize } from "@/types/semantic-types.gen";
import { parseByteSize } from "@/types/semantic-types.gen";
import { sumByteSizes } from "@/utils/byteSize";

export interface UseTextFileAttachmentOptions {
  limits: TextAttachmentLimits;
}

export interface UseTextFileAttachmentReturn {
  attachedTextFiles: AttachedTextFile[];
  ingest: (items: readonly AttachmentInputItem[]) => Promise<TextAttachmentIngestionResult>;
  attachText: (text: string) => TextAttachmentIngestionResult;
  removeTextFile: (clientId: ClientAttachmentId) => void;
  restoreTextFile: (clientId: ClientAttachmentId) => AttachedTextFile | null;
  editTextFile: (clientId: ClientAttachmentId, newText: string, newFilename: string) => SaveResult;
  clearTextFiles: () => void;
  buildTextAttachmentParts: () => TextAttachmentPart[];
  hasTextFiles: boolean;
  totalBytes: ByteSize;
}

/**
 * Text file attachment management hook.
 * Unlike useImageAttachment, there is no upload step: files are read and
 * validated locally, then merged into the message body at send time.
 */
export function useTextFileAttachment({ limits }: UseTextFileAttachmentOptions): UseTextFileAttachmentReturn {
  const [attachedTextFiles, setAttachedTextFiles] = useState<AttachedTextFile[]>([]);
  const attachedTextFilesRef = useRef<AttachedTextFile[]>([]);

  const updateAttachedTextFiles = useCallback((update: (current: AttachedTextFile[]) => AttachedTextFile[]) => {
    const next = update(attachedTextFilesRef.current);
    attachedTextFilesRef.current = next;
    setAttachedTextFiles(next);
  }, []);

  const ingest = useCallback(
    async (items: readonly AttachmentInputItem[]): Promise<TextAttachmentIngestionResult> => {
      const current = attachedTextFilesRef.current;
      const result = await ingestTextAttachmentItems(
        items,
        {
          currentTotalBytes: sumByteSizes(current.map((file) => file.sizeBytes)),
        },
        limits,
        createClientAttachmentId,
      );

      if (result.accepted.length > 0) {
        updateAttachedTextFiles((previous) => [...previous, ...result.accepted]);
      }
      return result;
    },
    [limits, updateAttachedTextFiles],
  );

  const removeTextFile = useCallback(
    (clientId: ClientAttachmentId) => {
      updateAttachedTextFiles((prev) => prev.filter((file) => file.clientId !== clientId));
    },
    [updateAttachedTextFiles],
  );

  const attachText = useCallback(
    (text: string): TextAttachmentIngestionResult => {
      const current = attachedTextFilesRef.current;
      const result = ingestRawTextAttachment(
        text,
        {
          currentTotalBytes: sumByteSizes(current.map((file) => file.sizeBytes)),
        },
        limits,
        createClientAttachmentId,
      );
      if (result.accepted.length > 0) {
        updateAttachedTextFiles((previous) => [...previous, ...result.accepted]);
      }
      return result;
    },
    [limits, updateAttachedTextFiles],
  );

  const restoreTextFile = useCallback(
    (clientId: ClientAttachmentId): AttachedTextFile | null => {
      const file = attachedTextFilesRef.current.find((candidate) => candidate.clientId === clientId) ?? null;
      if (!file) return null;
      updateAttachedTextFiles((prev) => prev.filter((candidate) => candidate.clientId !== clientId));
      return file;
    },
    [updateAttachedTextFiles],
  );

  const editTextFile = useCallback(
    (clientId: ClientAttachmentId, newText: string, newFilename: string): SaveResult => {
      const current = attachedTextFilesRef.current;
      const target = current.find((file) => file.clientId === clientId);
      if (!target) return { ok: false, reason: "attachment_not_found" };

      const filenameResult = parseEditableTextAttachmentFilename(newFilename);
      if (!filenameResult.ok) return filenameResult;

      const otherFilesTotalBytes = sumByteSizes(
        current.filter((file) => file.clientId !== clientId).map((file) => file.sizeBytes),
      );
      const result = validateEditedText(newText, { otherFilesTotalBytes }, limits);
      if (!result.ok) return result;

      updateAttachedTextFiles((prev) =>
        prev.map((file) =>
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
      // clientId-keyed, so the identity (unlike TextAttachmentPart's id/filename
      // fallback) never shifts across a filename edit.
      return { ok: true, identity: clientId };
    },
    [limits, updateAttachedTextFiles],
  );

  const clearTextFiles = useCallback(() => {
    updateAttachedTextFiles(() => []);
  }, [updateAttachedTextFiles]);

  const buildParts = useCallback(
    (): TextAttachmentPart[] => buildTextAttachmentParts(attachedTextFiles),
    [attachedTextFiles],
  );

  const totalBytes = sumByteSizes(attachedTextFiles.map((file) => file.sizeBytes));
  const hasTextFiles = attachedTextFiles.length > 0;

  return {
    attachedTextFiles,
    ingest,
    attachText,
    removeTextFile,
    restoreTextFile,
    editTextFile,
    clearTextFiles,
    buildTextAttachmentParts: buildParts,
    hasTextFiles,
    totalBytes,
  };
}
