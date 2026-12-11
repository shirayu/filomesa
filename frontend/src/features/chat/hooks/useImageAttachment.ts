import { useCallback, useEffect, useRef, useState } from "react";
import { v7 as uuidv7 } from "uuid";
import {
  type AttachmentIngestionResult,
  type AttachmentInputItem,
  ingestAttachmentItems,
} from "@/features/chat/attachments/attachmentIngestion";
import { normalizeAttachmentUploadError } from "@/features/chat/attachments/uploadError";
import { buildImagePartRepresentations } from "@/features/chat/messages/imageRepresentations";
import { IMAGE_MAX_PER_MESSAGE, IMAGE_TOTAL_MAX_BYTES } from "@/types/api/contracts.gen";
import type { LocalImagePartWithRepresentations } from "@/types/chat";
import { type ClientAttachmentId, createClientAttachmentId } from "@/types/local-ids";
import { type MediaAssetId, parseByteSize, parsePartId } from "@/types/semantic-types.gen";
import { sumByteSizes } from "@/utils/byteSize";
import type { UploadedVisionImage } from "../services/imageAttachmentService";
import { uploadVisionImage } from "../services/imageAttachmentService";
import type { AttachedImage, UseImageAttachmentOptions, UseImageAttachmentReturn } from "./useImageAttachment.types";
import { usePendingMediaCleanup } from "./usePendingMediaCleanup";

/** Maximum number of images that can be attached in one message */
export const MAX_IMAGE_ATTACHMENTS = IMAGE_MAX_PER_MESSAGE;
/** Maximum total size limit for backend validation (bytes) */
const MAX_TOTAL_BYTES = IMAGE_TOTAL_MAX_BYTES;

const isCurrentUploadingAttachment = (images: readonly AttachedImage[], clientId: ClientAttachmentId): boolean =>
  images.find((img) => img.clientId === clientId)?.state === "uploading";

/**
 * Image attachment management hook.
 * - Handles auto resize via Canvas API
 * - Uploads files to backend (POST /api/media/uploads)
 * - Converts attachments to ImagePart payloads
 */
export function useImageAttachment({
  client_image_resize_effective,
  client_image_resize_policy,
  client_image_resize_strategy,
}: UseImageAttachmentOptions): UseImageAttachmentReturn {
  const [attachedImages, setAttachedImages] = useState<AttachedImage[]>([]);
  const attachedImagesRef = useRef<AttachedImage[]>([]);
  const controllersRef = useRef(new Map<ClientAttachmentId, AbortController>());
  const { deletePendingKeys } = usePendingMediaCleanup();

  const updateAttachedImages = useCallback((update: (current: AttachedImage[]) => AttachedImage[]) => {
    const next = update(attachedImagesRef.current);
    attachedImagesRef.current = next;
    setAttachedImages(next);
  }, []);

  const completeUpload = useCallback(
    async (item: AttachedImage, controller: AbortController, uploaded: UploadedVisionImage) => {
      if (controllersRef.current.get(item.clientId) !== controller) {
        await deletePendingKeys([uploaded.pendingKey]);
        return;
      }
      controllersRef.current.delete(item.clientId);
      if (!isCurrentUploadingAttachment(attachedImagesRef.current, item.clientId)) {
        await deletePendingKeys([uploaded.pendingKey]);
        return;
      }
      const oldPendingKey = attachedImagesRef.current.find((img) => img.clientId === item.clientId)?.pendingKey;

      updateAttachedImages((prev) =>
        prev.map((img) =>
          img.clientId === item.clientId
            ? {
                ...img,
                blob: uploaded.blob,
                mimeType: uploaded.mimeType,
                contentType: uploaded.contentType,
                pendingKey: uploaded.pendingKey,
                uploadId: uploaded.uploadId,
                expiresAt: uploaded.expiresAt,
                state: "uploaded",
                error: null,
                errorCode: null,
                failureKind: null,
                retryable: false,
              }
            : img,
        ),
      );
      if (oldPendingKey && oldPendingKey !== uploaded.pendingKey) {
        void deletePendingKeys([oldPendingKey]);
      }
    },
    [deletePendingKeys, updateAttachedImages],
  );

  const uploadSingleImage = useCallback(
    async (item: AttachedImage) => {
      const controller = new AbortController();
      controllersRef.current.set(item.clientId, controller);
      try {
        const uploaded = await uploadVisionImage(item.blob, item.mimeType, {
          client_image_resize_effective,
          client_image_resize_policy,
          client_image_resize_strategy,
          signal: controller.signal,
        });
        await completeUpload(item, controller, uploaded);
      } catch (err) {
        if (controllersRef.current.get(item.clientId) !== controller || controller.signal.aborted) return;
        controllersRef.current.delete(item.clientId);
        const normalized = normalizeAttachmentUploadError(err);
        if (normalized.failureKind === "aborted") return;
        updateAttachedImages((prev) =>
          prev.map((img) =>
            img.clientId === item.clientId
              ? {
                  ...img,
                  state: "failed",
                  error: normalized.message,
                  errorCode: normalized.errorCode,
                  failureKind: normalized.failureKind,
                  retryable: normalized.retryable,
                }
              : img,
          ),
        );
      }
    },
    [
      client_image_resize_effective,
      client_image_resize_policy,
      client_image_resize_strategy,
      completeUpload,
      updateAttachedImages,
    ],
  );

  const ingest = useCallback(
    async (items: readonly AttachmentInputItem[]): Promise<AttachmentIngestionResult> => {
      const current = attachedImagesRef.current;
      const result = await ingestAttachmentItems(items, {
        currentCount: current.length,
        currentOriginalBytes: sumByteSizes(current.map((image) => image.originalSizeBytes)),
      });
      const newItems: AttachedImage[] = result.accepted.map((file) => ({
        clientId: createClientAttachmentId(),
        name: file.name,
        previewUrl: URL.createObjectURL(file),
        blob: file,
        originalSizeBytes: parseByteSize(file.size),
        mimeType: file.type,
        contentType: null,
        pendingKey: null,
        uploadId: null,
        expiresAt: null,
        state: "uploading",
        error: null,
        errorCode: null,
        failureKind: null,
        retryable: false,
      }));

      if (newItems.length > 0) {
        updateAttachedImages((previous) => [...previous, ...newItems]);
        void Promise.all(newItems.map(uploadSingleImage));
      }
      return result;
    },
    [updateAttachedImages, uploadSingleImage],
  );

  const removeImage = useCallback(
    (clientId: ClientAttachmentId) => {
      controllersRef.current.get(clientId)?.abort();
      controllersRef.current.delete(clientId);
      updateAttachedImages((prev) => {
        const target = prev.find((img) => img.clientId === clientId);
        if (target) {
          URL.revokeObjectURL(target.previewUrl);
          if (target.pendingKey) {
            void deletePendingKeys([target.pendingKey]);
          }
        }
        return prev.filter((img) => img.clientId !== clientId);
      });
    },
    [deletePendingKeys, updateAttachedImages],
  );

  const retryUpload = useCallback(
    async (clientId: ClientAttachmentId) => {
      const target = attachedImagesRef.current.find((img) => img.clientId === clientId);
      if (target?.state !== "failed" || !target.retryable) return;
      controllersRef.current.get(clientId)?.abort();
      controllersRef.current.delete(clientId);
      updateAttachedImages((prev) =>
        prev.map((img) =>
          img.clientId === clientId
            ? {
                ...img,
                state: "uploading",
                error: null,
                errorCode: null,
                failureKind: null,
                retryable: false,
              }
            : img,
        ),
      );
      await uploadSingleImage({
        ...target,
        state: "uploading",
        error: null,
        errorCode: null,
        failureKind: null,
        retryable: false,
      });
    },
    [updateAttachedImages, uploadSingleImage],
  );

  const clearImages = useCallback(() => {
    for (const controller of controllersRef.current.values()) controller.abort();
    controllersRef.current.clear();
    updateAttachedImages((prev) => {
      for (const img of prev) {
        URL.revokeObjectURL(img.previewUrl);
      }
      return [];
    });
  }, [updateAttachedImages]);

  useEffect(
    () => () => {
      for (const controller of controllersRef.current.values()) controller.abort();
      controllersRef.current.clear();
    },
    [],
  );

  const getPendingKeys = useCallback((): MediaAssetId[] => {
    return attachedImages.flatMap((img) => (img.pendingKey ? [img.pendingKey] : []));
  }, [attachedImages]);

  /**
   * Convert attached images to renderable image parts for optimistic UI state.
   * Save/provider boundaries strip representation URLs before transport.
   */
  const buildImageParts = useCallback((): LocalImagePartWithRepresentations[] => {
    return attachedImages
      .filter((img) => img.pendingKey !== null && img.state === "uploaded")
      .map((img) => {
        const assetId = img.pendingKey!;
        return {
          id: parsePartId(uuidv7()),
          type: "image" as const,
          media_type: img.contentType!,
          media_asset_id: assetId,
          filename: img.name,
          quality_hint: "auto",
          original_size_bytes: img.originalSizeBytes,
          ...buildImagePartRepresentations(assetId),
        };
      });
  }, [attachedImages]);

  const isUploading = attachedImages.some((img) => img.state === "uploading");
  const hasFailedImages = attachedImages.some((img) => img.state === "failed");
  const totalBytes = sumByteSizes(attachedImages.map((img) => img.originalSizeBytes));
  const exceedsLimit = totalBytes > MAX_TOTAL_BYTES;
  const hasImages = attachedImages.length > 0;

  return {
    attachedImages,
    ingest,
    removeImage,
    retryUpload,
    clearImages,
    getPendingKeys,
    buildImageParts,
    hasImages,
    isUploading,
    hasFailedImages,
    totalBytes,
    exceedsLimit,
  };
}
