import { useCallback, useRef } from "react";
import { normalizeAttachmentUploadError } from "@/features/chat/attachments/uploadError";
import { uploadVisionImage } from "@/features/chat/services/imageAttachmentService";
import type { ClientImageResizePolicy } from "@/types/api/types.gen";
import type { ClientAttachmentId } from "@/types/local-ids";
import type { MediaAssetId } from "@/types/semantic-types.gen";
import type { ClientImageResizeStrategy } from "./internal/imageResize";
import type { ComposerAttachment } from "./useComposerAttachments.types";
import type { AttachedImage } from "./useImageAttachment.types";

type AttachmentStateRef = { current: ComposerAttachment[] };
type UpdateAttachments = (update: (current: ComposerAttachment[]) => ComposerAttachment[]) => void;
type DeletePendingKeys = (keys: readonly MediaAssetId[]) => Promise<void>;
type ImageEntry = Extract<ComposerAttachment, { kind: "image" }>;

const imageEntries = (attachments: readonly ComposerAttachment[]): ImageEntry[] =>
  attachments.filter((attachment): attachment is ImageEntry => attachment.kind === "image");

const markFailure = (
  updateAttachments: UpdateAttachments,
  clientId: ClientAttachmentId,
  normalized: ReturnType<typeof normalizeAttachmentUploadError>,
) => {
  updateAttachments((previous) =>
    previous.map((entry) =>
      entry.kind === "image" && entry.clientId === clientId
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

export interface UseComposerImageUploadOptions {
  attachmentsRef: AttachmentStateRef;
  updateAttachments: UpdateAttachments;
  deletePendingKeys: DeletePendingKeys;
  clientImageResizeEffective: boolean;
  clientImageResizePolicy?: ClientImageResizePolicy;
  clientImageResizeStrategy?: ClientImageResizeStrategy;
}

export function useComposerImageUpload({
  attachmentsRef,
  updateAttachments,
  deletePendingKeys,
  clientImageResizeEffective,
  clientImageResizePolicy,
  clientImageResizeStrategy,
}: UseComposerImageUploadOptions) {
  const controllersRef = useRef(new Map<ClientAttachmentId, AbortController>());

  const completeUpload = useCallback(
    async (
      item: AttachedImage,
      controller: AbortController,
      uploaded: Awaited<ReturnType<typeof uploadVisionImage>>,
    ) => {
      if (controllersRef.current.get(item.clientId) !== controller) {
        await deletePendingKeys([uploaded.pendingKey]);
        return;
      }
      controllersRef.current.delete(item.clientId);
      const current = imageEntries(attachmentsRef.current);
      if (!current.some((entry) => entry.clientId === item.clientId && entry.item.state === "uploading")) {
        await deletePendingKeys([uploaded.pendingKey]);
        return;
      }
      const oldPendingKey = current.find((entry) => entry.clientId === item.clientId)?.item.pendingKey;
      updateAttachments((previous) =>
        previous.map((entry) =>
          entry.kind === "image" && entry.clientId === item.clientId
            ? {
                ...entry,
                item: {
                  ...entry.item,
                  blob: uploaded.blob,
                  mimeType: uploaded.mimeType,
                  contentType: uploaded.contentType,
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

  const uploadImage = useCallback(
    async (item: AttachedImage) => {
      const controller = new AbortController();
      controllersRef.current.set(item.clientId, controller);
      try {
        const uploaded = await uploadVisionImage(item.blob, item.mimeType, {
          client_image_resize_effective: clientImageResizeEffective,
          client_image_resize_policy: clientImageResizePolicy,
          client_image_resize_strategy: clientImageResizeStrategy,
          signal: controller.signal,
        });
        await completeUpload(item, controller, uploaded);
      } catch (error) {
        if (controllersRef.current.get(item.clientId) !== controller || controller.signal.aborted) return;
        controllersRef.current.delete(item.clientId);
        const normalized = normalizeAttachmentUploadError(error);
        if (normalized.failureKind !== "aborted") markFailure(updateAttachments, item.clientId, normalized);
      }
    },
    [clientImageResizeEffective, clientImageResizePolicy, clientImageResizeStrategy, completeUpload, updateAttachments],
  );

  const removeImage = useCallback(
    (clientId: ClientAttachmentId) => {
      controllersRef.current.get(clientId)?.abort();
      controllersRef.current.delete(clientId);
      updateAttachments((previous) => {
        const target = imageEntries(previous).find((entry) => entry.clientId === clientId);
        if (target) {
          URL.revokeObjectURL(target.item.previewUrl);
          if (target.item.pendingKey) void deletePendingKeys([target.item.pendingKey]);
        }
        return previous.filter((entry) => entry.clientId !== clientId);
      });
    },
    [deletePendingKeys, updateAttachments],
  );

  const retryImageUpload = useCallback(
    async (clientId: ClientAttachmentId) => {
      const target = imageEntries(attachmentsRef.current).find((entry) => entry.clientId === clientId)?.item;
      if (target?.state !== "failed" || !target.retryable) return;
      updateAttachments((previous) =>
        previous.map((entry) =>
          entry.kind === "image" && entry.clientId === clientId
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
      await uploadImage({
        ...target,
        state: "uploading",
        error: null,
        errorCode: null,
        failureKind: null,
        retryable: false,
      });
    },
    [attachmentsRef, updateAttachments, uploadImage],
  );

  const dispose = useCallback(() => {
    for (const controller of controllersRef.current.values()) controller.abort();
    controllersRef.current.clear();
    for (const entry of attachmentsRef.current) if (entry.kind === "image") URL.revokeObjectURL(entry.item.previewUrl);
  }, [attachmentsRef]);

  return { uploadImage, removeImage, retryImageUpload, dispose };
}
