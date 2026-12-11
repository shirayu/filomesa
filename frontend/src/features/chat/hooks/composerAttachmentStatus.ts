import {
  AUDIO_MAX_BYTES,
  AUDIO_MAX_PER_MESSAGE,
  IMAGE_MAX_PER_MESSAGE,
  IMAGE_TOTAL_MAX_BYTES,
} from "@/types/api/contracts.gen";
import { type ComposerAttachment, getComposerAttachmentAdmissionState } from "./useComposerAttachments.types";

export interface ComposerAttachmentStatus {
  hasImages: boolean;
  hasAudios: boolean;
  hasTextFiles: boolean;
  isUploading: boolean;
  hasFailedImages: boolean;
  hasFailedAudios: boolean;
  exceedsLimit: boolean;
}

export const getComposerAttachmentStatus = (attachments: readonly ComposerAttachment[]): ComposerAttachmentStatus => {
  const { imageCount, audioCount, imageBytes } = getComposerAttachmentAdmissionState(attachments);
  const imageAttachments = attachments.filter(
    (item) => item.kind === "image" || (item.kind === "existing" && item.item.kind === "image"),
  );
  const audioAttachments = attachments.filter(
    (item) => item.kind === "audio" || (item.kind === "existing" && item.item.kind === "audio"),
  );
  return {
    hasImages: imageAttachments.length > 0,
    hasAudios: audioAttachments.length > 0,
    hasTextFiles: attachments.some((item) => item.kind === "text"),
    isUploading: attachments.some(
      (item) => (item.kind === "image" || item.kind === "audio") && item.item.state === "uploading",
    ),
    hasFailedImages: attachments.some((item) => item.kind === "image" && item.item.state === "failed"),
    hasFailedAudios: attachments.some((item) => item.kind === "audio" && item.item.state === "failed"),
    exceedsLimit:
      imageBytes > IMAGE_TOTAL_MAX_BYTES ||
      imageCount > IMAGE_MAX_PER_MESSAGE ||
      audioAttachments.some((item) => item.kind === "audio" && item.item.originalSizeBytes > AUDIO_MAX_BYTES) ||
      audioAttachments.some(
        (item) =>
          item.kind === "existing" && item.item.kind === "audio" && item.item.originalSizeBytes > AUDIO_MAX_BYTES,
      ) ||
      audioCount > AUDIO_MAX_PER_MESSAGE,
  };
};
