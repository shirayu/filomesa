import type { AttachmentIngestionResult, AttachmentInputItem } from "@/features/chat/attachments/attachmentIngestion";
import type { EditPendingImage } from "@/features/chat/messages/editing";
import type { Message, RenderableImagePart } from "@/types/chat";
import type { ClientAttachmentId } from "@/types/local-ids";
import type { ByteSize, ImagePartIdentity } from "@/types/semantic-types.gen";

export interface EditAttachmentState {
  retainedImageParts: RenderableImagePart[];
  pendingImages: EditPendingImage[];
  isUploading: boolean;
  knownTotalBytes: ByteSize;
  exceedsLimit: boolean;
  canSave: boolean;
}

export interface EditAttachmentActions {
  getGeneration: () => number;
  begin: (message: Message) => void;
  ingest: (items: readonly AttachmentInputItem[]) => Promise<AttachmentIngestionResult>;
  removeRetained: (identity: ImagePartIdentity) => void;
  removePending: (clientId: ClientAttachmentId) => void;
  retryPending: (clientId: ClientAttachmentId) => Promise<void>;
  buildImageParts: () => Promise<RenderableImagePart[] | null>;
  saveSucceeded: (generation?: number) => void;
  saveFailed: (generation?: number) => Promise<void>;
  discard: () => Promise<void>;
}
