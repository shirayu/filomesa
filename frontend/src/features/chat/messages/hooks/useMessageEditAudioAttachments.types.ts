import type {
  AcceptedAudioAttachment,
  AttachmentIngestionResult,
  AttachmentInputItem,
} from "@/features/chat/attachments/attachmentIngestion";
import type { EditPendingAudio } from "@/features/chat/messages/editing";
import type { Message, RenderableInputAudioPart } from "@/types/chat";
import type { ClientAttachmentId } from "@/types/local-ids";
import type { AudioPartIdentity, ByteSize } from "@/types/semantic-types.gen";

export interface EditAudioAttachmentState {
  retainedAudioParts: RenderableInputAudioPart[];
  pendingAudios: EditPendingAudio[];
  isUploading: boolean;
  knownTotalBytes: ByteSize;
  exceedsLimit: boolean;
  canSave: boolean;
}

export interface EditAudioAttachmentActions {
  getGeneration: () => number;
  begin: (message: Message) => void;
  ingest: (items: readonly AttachmentInputItem[]) => Promise<AttachmentIngestionResult<AcceptedAudioAttachment>>;
  removeRetained: (identity: AudioPartIdentity) => void;
  removePending: (clientId: ClientAttachmentId) => void;
  retryPending: (clientId: ClientAttachmentId) => Promise<void>;
  buildAudioParts: () => Promise<RenderableInputAudioPart[] | null>;
  saveSucceeded: (generation?: number) => void;
  saveFailed: (generation?: number) => Promise<void>;
  discard: () => Promise<void>;
}
