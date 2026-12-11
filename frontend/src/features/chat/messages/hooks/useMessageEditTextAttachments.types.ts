import type { AttachmentInputItem } from "@/features/chat/attachments/attachmentIngestion";
import type { SaveResult, TextAttachmentIngestionResult } from "@/features/chat/attachments/textFileIngestion";
import type { EditPendingTextFile } from "@/features/chat/messages/editing";
import type { TextAttachmentPart } from "@/types/api/types.gen";
import type { Message } from "@/types/chat";
import type { ClientAttachmentId } from "@/types/local-ids";
import type { ByteSize, TextAttachmentIdentity } from "@/types/semantic-types.gen";

export interface EditTextAttachmentState {
  retainedTextAttachmentParts: TextAttachmentPart[];
  pendingTextFiles: EditPendingTextFile[];
  knownTotalBytes: ByteSize;
  exceedsLimit: boolean;
  canSave: boolean;
}

export interface EditTextAttachmentActions {
  begin: (message: Message) => void;
  ingest: (items: readonly AttachmentInputItem[]) => Promise<TextAttachmentIngestionResult>;
  removeRetained: (identity: TextAttachmentIdentity) => void;
  removePending: (clientId: ClientAttachmentId) => void;
  editRetained: (
    identity: TextAttachmentIdentity,
    newText: string,
    newFilename: string,
  ) => SaveResult<TextAttachmentIdentity>;
  editPending: (clientId: ClientAttachmentId, newText: string, newFilename: string) => SaveResult;
  buildTextAttachmentParts: () => TextAttachmentPart[];
  saveSucceeded: () => void;
  discard: () => void;
}
