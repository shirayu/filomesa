import type { AttachmentIngestionResult, AttachmentInputItem } from "@/features/chat/attachments/attachmentIngestion";
import type { AttachmentUploadFailureKind } from "@/features/chat/attachments/uploadError";
import type { ErrorCode } from "@/types/api/contracts.gen";
import type { ClientImageResizePolicy } from "@/types/api/types.gen";
import type { LocalImagePartWithRepresentations } from "@/types/chat";
import type { ClientAttachmentId } from "@/types/local-ids";
import type { ByteSize, MediaAssetId } from "@/types/semantic-types.gen";
import type { ClientImageResizeStrategy } from "./internal/imageResize";

export type AttachmentUploadState = "uploading" | "uploaded" | "failed";

export interface AttachedImage {
  clientId: ClientAttachmentId;
  name: string;
  previewUrl: string;
  blob: Blob;
  originalSizeBytes: ByteSize;
  mimeType: string;
  /** Canonical content type of the registered original variant; null until upload completes. */
  contentType: string | null;
  pendingKey: MediaAssetId | null;
  uploadId: MediaAssetId | null;
  expiresAt: string | null;
  state: AttachmentUploadState;
  error: string | null;
  errorCode: ErrorCode | null;
  failureKind: AttachmentUploadFailureKind | null;
  retryable: boolean;
}

export interface UseImageAttachmentOptions {
  client_image_resize_effective: boolean;
  client_image_resize_policy?: ClientImageResizePolicy;
  client_image_resize_strategy?: ClientImageResizeStrategy;
}

export interface UseImageAttachmentReturn {
  attachedImages: AttachedImage[];
  ingest: (items: readonly AttachmentInputItem[]) => Promise<AttachmentIngestionResult>;
  removeImage: (clientId: ClientAttachmentId) => void;
  retryUpload: (clientId: ClientAttachmentId) => Promise<void>;
  clearImages: () => void;
  getPendingKeys: () => MediaAssetId[];
  buildImageParts: () => LocalImagePartWithRepresentations[];
  hasImages: boolean;
  isUploading: boolean;
  hasFailedImages: boolean;
  totalBytes: ByteSize;
  exceedsLimit: boolean;
}
