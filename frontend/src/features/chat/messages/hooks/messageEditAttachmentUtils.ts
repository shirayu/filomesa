import { v7 as uuidv7 } from "uuid";
import type { NormalizedAttachmentUploadError } from "@/features/chat/attachments/uploadError";
import type { EditPendingImage } from "@/features/chat/messages/editing";
import { buildImagePartRepresentations } from "@/features/chat/messages/imageRepresentations";
import type { UploadedVisionImage } from "@/features/chat/services/imageAttachmentService";
import { IMAGE_MAX_PER_MESSAGE } from "@/types/api/contracts.gen";
import type { LocalImagePartWithRepresentations, RenderableImagePart } from "@/types/chat";
import { createClientAttachmentId } from "@/types/local-ids";
import type { ByteSize, MediaAssetId } from "@/types/semantic-types.gen";
import { parseByteSize, parsePartId } from "@/types/semantic-types.gen";
import { sumByteSizes } from "@/utils/byteSize";

export const getPendingKeys = (images: readonly EditPendingImage[]): MediaAssetId[] =>
  images.flatMap((image) => (image.pendingKey ? [image.pendingKey] : []));

export const revokePendingPreviews = (images: readonly EditPendingImage[]) => {
  for (const image of images) URL.revokeObjectURL(image.previewUrl);
};

export const getKnownOriginalBytes = (
  retained: readonly RenderableImagePart[],
  pending: readonly EditPendingImage[],
): ByteSize =>
  sumByteSizes([
    // Assets with an unknown original size are excluded from the sum instead of being counted as 0 bytes.
    ...retained.flatMap((image) => (image.original_size_bytes == null ? [] : [image.original_size_bytes])),
    ...pending.map((image) => image.originalSizeBytes),
  ]);

export const canSaveEditAttachments = (
  retainedCount: number,
  pending: readonly EditPendingImage[],
  exceedsLimit: boolean,
  isUploading: boolean,
): boolean =>
  retainedCount + pending.length <= IMAGE_MAX_PER_MESSAGE &&
  !exceedsLimit &&
  !isUploading &&
  pending.every((image) => image.state !== "failed");

export const createPendingEditImage = (file: File): EditPendingImage => ({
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
});

export const markEditImageUploading = (image: EditPendingImage): EditPendingImage => ({
  ...image,
  state: "uploading",
  error: null,
  errorCode: null,
  failureKind: null,
  retryable: false,
});

export const markEditImageUploaded = (image: EditPendingImage, uploaded: UploadedVisionImage): EditPendingImage => ({
  ...image,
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
});

export const markEditImageFailed = (
  image: EditPendingImage,
  normalized: NormalizedAttachmentUploadError,
): EditPendingImage => ({
  ...image,
  state: "failed",
  error: normalized.message,
  errorCode: normalized.errorCode,
  failureKind: normalized.failureKind,
  retryable: normalized.retryable,
});

export const markEditImageNeedsReupload = (image: EditPendingImage): EditPendingImage => ({
  ...image,
  contentType: null,
  pendingKey: null,
  uploadId: null,
  expiresAt: null,
  state: "needs_reupload",
  error: null,
  errorCode: null,
  failureKind: null,
  retryable: true,
});

export const pendingEditImageToPart = (image: EditPendingImage): LocalImagePartWithRepresentations => ({
  id: parsePartId(uuidv7()),
  type: "image",
  media_type: image.contentType!,
  media_asset_id: image.pendingKey!,
  filename: image.name,
  quality_hint: "auto",
  original_size_bytes: image.originalSizeBytes,
  ...buildImagePartRepresentations(image.pendingKey!),
});
