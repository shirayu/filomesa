import type { ExistingMediaAttachment } from "@/features/chat/attachments/mediaSelection";
import type { AttachmentUploadFailureKind } from "@/features/chat/attachments/uploadError";
import type {
  ExistingSessionPersistenceEvidence,
  PersistedActionStep,
  PersistenceEvidence,
} from "@/features/chat/persistence/evidence";
import type { ChatBoundaryKey } from "@/features/chat/shared/chatBoundaryKey";
import type { ErrorCode } from "@/types/api/contracts.gen";
import type { TextAttachmentPart } from "@/types/api/types.gen";
import type { Message, RenderableImagePart, RenderableInputAudioPart } from "@/types/chat";
import type { ClientAttachmentId } from "@/types/local-ids";
import type { ByteSize, MediaAssetId, MessageId, TextAttachmentFilename } from "@/types/semantic-types.gen";

export type EditUploadState = "uploading" | "uploaded" | "failed" | "needs_reupload";

export interface EditPendingImage {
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
  state: EditUploadState;
  error: string | null;
  errorCode: ErrorCode | null;
  failureKind: AttachmentUploadFailureKind | null;
  retryable: boolean;
}

export interface EditPendingAudio {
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
  state: EditUploadState;
  error: string | null;
  errorCode: ErrorCode | null;
  failureKind: AttachmentUploadFailureKind | null;
  retryable: boolean;
}

/**
 * A text attachment being edited. Unlike EditPendingImage there is no upload
 * step, so this doubles as both the "new" and "ready to save" representation.
 */
export interface EditPendingTextFile {
  clientId: ClientAttachmentId;
  name: TextAttachmentFilename;
  sizeBytes: ByteSize;
  text: string;
}

export interface MessageEditDraft {
  textContent: string;
  retainedImageParts: RenderableImagePart[];
  pendingImages: EditPendingImage[];
  retainedAudioParts: RenderableInputAudioPart[];
  pendingAudios: EditPendingAudio[];
  retainedTextAttachmentParts: TextAttachmentPart[];
  pendingTextFiles: EditPendingTextFile[];
}

export type EditAttachmentOrderKind = "image" | "audio" | "text";

export type EditAttachmentKey = string;

export type EditAttachmentOrderEntry = {
  key: EditAttachmentKey;
  kind: EditAttachmentOrderKind;
};

export type EditAttachmentPart = RenderableImagePart | RenderableInputAudioPart | TextAttachmentPart;

export type EditOrderedAttachment = EditAttachmentOrderEntry & {
  part: EditAttachmentPart;
};

export type EditLibraryAttachment = ExistingMediaAttachment & {
  part: RenderableImagePart | RenderableInputAudioPart;
};

export interface EditMessageInput {
  textContent: string;
  imageParts: RenderableImagePart[];
  triggerResponse: boolean;
}

export interface EditMessageCommand {
  source: Message;
  textContent: string;
  imageParts: RenderableImagePart[];
  audioParts: RenderableInputAudioPart[];
  textAttachmentParts: TextAttachmentPart[];
  /** Complete attachment order, resolved to saved part identities by the edit owner. */
  attachmentOrder?: readonly EditAttachmentOrderEntry[];
  /** Exact key-to-part resolution produced by the edit owner for ordered saves. */
  orderedAttachments?: readonly EditOrderedAttachment[];
  action: "save" | "save-and-submit";
  keepDescendants?: boolean;
  boundaryKey: ChatBoundaryKey;
}

export interface ContinueMessageCommand {
  messageId: MessageId;
  sourceMessage?: Message;
  editedContent?: string;
  deleteSourceAfterContinue?: boolean;
  signal: AbortSignal;
  assistantEditContinuationProjectionToken?: symbol;
}

export type EditMessageResult =
  | { status: "unchanged" }
  | {
      status: "saved";
      messageId: MessageId;
      saveStatus?: "saved" | "failed" | "aborted";
      /** Runs after the edit UI has closed and the saved state is no longer a draft. */
      afterSave?: () => void;
      persistenceEvidence?: PersistenceEvidence;
      persistenceEvidenceByStep?: Partial<Record<PersistedActionStep, ExistingSessionPersistenceEvidence>>;
      expectedMessageIdByStep?: Partial<Record<PersistedActionStep, MessageId>>;
      expectedDeletedSourceMessageIdByStep?: Partial<Record<PersistedActionStep, MessageId>>;
    }
  | {
      status: "saved-and-submitted";
      messageId: MessageId;
      saveStatus?: "saved" | "failed" | "aborted";
      /** Runs after the edit UI has closed and the saved state is no longer a draft. */
      afterSave?: () => void;
      persistenceEvidence?: PersistenceEvidence;
      persistenceEvidenceByStep?: Partial<Record<PersistedActionStep, ExistingSessionPersistenceEvidence>>;
      expectedMessageIdByStep?: Partial<Record<PersistedActionStep, MessageId>>;
      expectedDeletedSourceMessageIdByStep?: Partial<Record<PersistedActionStep, MessageId>>;
    }
  | { status: "rejected"; reason: "invalid" | "role" | "capability" | "boundary" | "mutation-unavailable" }
  | { status: "failed"; error: unknown; retryable: boolean };
