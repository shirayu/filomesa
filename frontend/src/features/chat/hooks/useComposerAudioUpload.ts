import { useCallback, useRef } from "react";
import { normalizeAttachmentUploadError } from "@/features/chat/attachments/uploadError";
import { uploadAudio } from "@/features/chat/services/audioAttachmentService";
import type { ClientAttachmentId } from "@/types/local-ids";
import type { MediaAssetId } from "@/types/semantic-types.gen";
import type { AttachedAudio } from "./useAudioAttachment.types";
import type { ComposerAttachment } from "./useComposerAttachments.types";

type AttachmentStateRef = { current: ComposerAttachment[] };
type UpdateAttachments = (update: (current: ComposerAttachment[]) => ComposerAttachment[]) => void;
type DeletePendingKeys = (keys: readonly MediaAssetId[]) => Promise<void>;
type AudioEntry = Extract<ComposerAttachment, { kind: "audio" }>;

const audioEntries = (attachments: readonly ComposerAttachment[]): AudioEntry[] =>
  attachments.filter((attachment): attachment is AudioEntry => attachment.kind === "audio");

const markFailure = (
  updateAttachments: UpdateAttachments,
  clientId: ClientAttachmentId,
  normalized: ReturnType<typeof normalizeAttachmentUploadError>,
) => {
  updateAttachments((previous) =>
    previous.map((entry) =>
      entry.kind === "audio" && entry.clientId === clientId
        ? {
            ...entry,
            item: {
              ...entry.item,
              state: "failed" as const,
              error: normalized.message,
              errorCode: normalized.errorCode,
              failureKind: normalized.failureKind,
              retryable: normalized.retryable,
            },
          }
        : entry,
    ),
  );
};

export interface UseComposerAudioUploadOptions {
  attachmentsRef: AttachmentStateRef;
  updateAttachments: UpdateAttachments;
  deletePendingKeys: DeletePendingKeys;
}

export function useComposerAudioUpload({
  attachmentsRef,
  updateAttachments,
  deletePendingKeys,
}: UseComposerAudioUploadOptions) {
  const controllersRef = useRef(new Map<ClientAttachmentId, AbortController>());

  const completeUpload = useCallback(
    async (item: AttachedAudio, controller: AbortController, uploaded: Awaited<ReturnType<typeof uploadAudio>>) => {
      if (controllersRef.current.get(item.clientId) !== controller) {
        await deletePendingKeys([uploaded.pendingKey]);
        return;
      }
      controllersRef.current.delete(item.clientId);
      const current = audioEntries(attachmentsRef.current);
      if (!current.some((entry) => entry.clientId === item.clientId && entry.item.state === "uploading")) {
        await deletePendingKeys([uploaded.pendingKey]);
        return;
      }
      const oldPendingKey = current.find((entry) => entry.clientId === item.clientId)?.item.pendingKey;
      updateAttachments((previous) =>
        previous.map((entry) =>
          entry.kind === "audio" && entry.clientId === item.clientId
            ? {
                ...entry,
                item: {
                  ...entry.item,
                  blob: uploaded.blob,
                  mimeType: uploaded.mimeType,
                  format: uploaded.format,
                  pendingKey: uploaded.pendingKey,
                  uploadId: uploaded.uploadId,
                  expiresAt: uploaded.expiresAt,
                  state: "uploaded" as const,
                  error: null,
                  errorCode: null,
                  failureKind: null,
                  retryable: false,
                },
              }
            : entry,
        ),
      );
      if (oldPendingKey && oldPendingKey !== uploaded.pendingKey) void deletePendingKeys([oldPendingKey]);
    },
    [attachmentsRef, deletePendingKeys, updateAttachments],
  );

  const uploadAudioAttachment = useCallback(
    async (item: AttachedAudio) => {
      const controller = new AbortController();
      controllersRef.current.set(item.clientId, controller);
      try {
        const uploaded = await uploadAudio(item.blob, item.mimeType, { signal: controller.signal });
        await completeUpload(item, controller, uploaded);
      } catch (error) {
        if (controllersRef.current.get(item.clientId) !== controller || controller.signal.aborted) return;
        controllersRef.current.delete(item.clientId);
        const normalized = normalizeAttachmentUploadError(error);
        if (normalized.failureKind !== "aborted") markFailure(updateAttachments, item.clientId, normalized);
      }
    },
    [completeUpload, updateAttachments],
  );

  const removeAudio = useCallback(
    (clientId: ClientAttachmentId) => {
      controllersRef.current.get(clientId)?.abort();
      controllersRef.current.delete(clientId);
      updateAttachments((previous) => {
        const target = audioEntries(previous).find((entry) => entry.clientId === clientId);
        if (target) {
          URL.revokeObjectURL(target.item.previewUrl);
          if (target.item.pendingKey) void deletePendingKeys([target.item.pendingKey]);
        }
        return previous.filter((entry) => entry.clientId !== clientId);
      });
    },
    [deletePendingKeys, updateAttachments],
  );

  const retryAudioUpload = useCallback(
    async (clientId: ClientAttachmentId) => {
      const target = audioEntries(attachmentsRef.current).find((entry) => entry.clientId === clientId)?.item;
      if (target?.state !== "failed" || !target.retryable) return;
      updateAttachments((previous) =>
        previous.map((entry) =>
          entry.kind === "audio" && entry.clientId === clientId
            ? {
                ...entry,
                item: {
                  ...entry.item,
                  state: "uploading" as const,
                  error: null,
                  errorCode: null,
                  failureKind: null,
                  retryable: false,
                },
              }
            : entry,
        ),
      );
      await uploadAudioAttachment({
        ...target,
        state: "uploading",
        error: null,
        errorCode: null,
        failureKind: null,
        retryable: false,
      });
    },
    [attachmentsRef, updateAttachments, uploadAudioAttachment],
  );

  const dispose = useCallback(() => {
    for (const controller of controllersRef.current.values()) controller.abort();
    controllersRef.current.clear();
    for (const entry of attachmentsRef.current) if (entry.kind === "audio") URL.revokeObjectURL(entry.item.previewUrl);
  }, [attachmentsRef]);

  return { uploadAudioAttachment, removeAudio, retryAudioUpload, dispose };
}
