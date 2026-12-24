import { useCallback } from "react";
import {
  type AttachmentIngestionResult,
  type AttachmentInputItem,
  ingestAttachmentItems,
  ingestAudioAttachmentItems,
} from "@/features/chat/attachments/attachmentIngestion";
import type { ClientImageResizePolicy } from "@/types/api/types.gen";
import { createClientAttachmentId } from "@/types/local-ids";
import type { MediaAssetId } from "@/types/semantic-types.gen";
import { parseByteSize } from "@/types/semantic-types.gen";
import type { ClientImageResizeStrategy } from "./internal/imageResize";
import type { AttachedAudio } from "./useAudioAttachment.types";
import { type ComposerAttachment, getComposerAttachmentAdmissionState } from "./useComposerAttachments.types";
import { useComposerAudioUpload } from "./useComposerAudioUpload";
import { useComposerImageUpload } from "./useComposerImageUpload";
import type { AttachedImage } from "./useImageAttachment.types";

type AttachmentStateRef = { current: ComposerAttachment[] };
type UpdateAttachments = (update: (current: ComposerAttachment[]) => ComposerAttachment[]) => void;
type DeletePendingKeys = (keys: readonly MediaAssetId[]) => Promise<void>;

export interface UseComposerAttachmentUploadsOptions {
  attachmentsRef: AttachmentStateRef;
  updateAttachments: UpdateAttachments;
  deletePendingKeys: DeletePendingKeys;
  clientImageResizeEffective: boolean;
  clientImageResizePolicy?: ClientImageResizePolicy;
  clientImageResizeStrategy?: ClientImageResizeStrategy;
}

export function useComposerAttachmentUploads({
  attachmentsRef,
  updateAttachments,
  deletePendingKeys,
  clientImageResizeEffective,
  clientImageResizePolicy,
  clientImageResizeStrategy,
}: UseComposerAttachmentUploadsOptions) {
  const image = useComposerImageUpload({
    attachmentsRef,
    updateAttachments,
    deletePendingKeys,
    clientImageResizeEffective,
    clientImageResizePolicy,
    clientImageResizeStrategy,
  });
  const audio = useComposerAudioUpload({ attachmentsRef, updateAttachments, deletePendingKeys });

  const ingestImages = useCallback(
    async (items: readonly AttachmentInputItem[]): Promise<AttachmentIngestionResult> => {
      const current = getComposerAttachmentAdmissionState(attachmentsRef.current);
      const result = await ingestAttachmentItems(items, {
        currentCount: current.imageCount,
        currentOriginalBytes: current.imageBytes,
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
        updateAttachments((previous) => [
          ...previous,
          ...newItems.map((item) => ({ kind: "image" as const, clientId: item.clientId, item })),
        ]);
        void Promise.all(newItems.map(image.uploadImage));
      }
      return result;
    },
    [attachmentsRef, image.uploadImage, updateAttachments],
  );

  const ingestAudios = useCallback(
    async (items: readonly AttachmentInputItem[]) => {
      const current = getComposerAttachmentAdmissionState(attachmentsRef.current);
      const result = await ingestAudioAttachmentItems(items, {
        currentCount: current.audioCount,
        currentOriginalBytes: parseByteSize(0),
      });
      const newItems: AttachedAudio[] = result.accepted.map(({ file, mimeType, format }) => ({
        clientId: createClientAttachmentId(),
        name: file.name,
        previewUrl: URL.createObjectURL(file),
        blob: file,
        originalSizeBytes: parseByteSize(file.size),
        mimeType,
        format,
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
        updateAttachments((previous) => [
          ...previous,
          ...newItems.map((item) => ({ kind: "audio" as const, clientId: item.clientId, item })),
        ]);
        void Promise.all(newItems.map(audio.uploadAudioAttachment));
      }
      return result;
    },
    [attachmentsRef, audio.uploadAudioAttachment, updateAttachments],
  );

  const disposeImages = image.dispose;
  const disposeAudio = audio.dispose;
  const disposeUploads = useCallback(() => {
    disposeImages();
    disposeAudio();
  }, [disposeAudio, disposeImages]);

  return {
    ingestImages,
    ingestAudios,
    removeImage: image.removeImage,
    removeAudio: audio.removeAudio,
    retryImageUpload: image.retryImageUpload,
    retryAudioUpload: audio.retryAudioUpload,
    disposeUploads,
  };
}
