import type {
  AcceptedAudioAttachment,
  AttachmentIngestionResult,
  AttachmentInputItem,
} from "@/features/chat/attachments/attachmentIngestion";
import type { AttachmentUploadFailureKind } from "@/features/chat/attachments/uploadError";
import type { ErrorCode } from "@/types/api/contracts.gen";
import type { LocalInputAudioPartWithRepresentations } from "@/types/chat";
import type { ClientAttachmentId } from "@/types/local-ids";
import type { ByteSize, MediaAssetId } from "@/types/semantic-types.gen";

export type AttachedAudio = {
  clientId: ClientAttachmentId;
  name: string;
  previewUrl: string;
  blob: Blob;
  originalSizeBytes: ByteSize;
  mimeType: string;
  format: string;
  pendingKey: MediaAssetId | null;
  uploadId: MediaAssetId | null;
  expiresAt: string | null;
  state: "uploading" | "uploaded" | "failed";
  error: string | null;
  errorCode: ErrorCode | null;
  failureKind: AttachmentUploadFailureKind | null;
  retryable: boolean;
};

export interface UseAudioAttachmentReturn {
  attachedAudios: AttachedAudio[];
  ingest: (items: readonly AttachmentInputItem[]) => Promise<AttachmentIngestionResult<AcceptedAudioAttachment>>;
  removeAudio: (clientId: ClientAttachmentId) => void;
  retryUpload: (clientId: ClientAttachmentId) => Promise<void>;
  clearAudios: () => void;
  getPendingKeys: () => MediaAssetId[];
  buildAudioParts: () => LocalInputAudioPartWithRepresentations[];
  hasAudios: boolean;
  isUploading: boolean;
  hasFailedAudios: boolean;
  exceedsLimit: boolean;
}
