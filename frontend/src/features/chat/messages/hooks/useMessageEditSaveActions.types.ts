import type { ChatBoundaryKey } from "@/features/chat/shared/chatBoundaryKey";
import type { MessageId } from "@/types/semantic-types.gen";

export interface MessageEditOperation {
  token: symbol;
  boundaryKey: ChatBoundaryKey;
  messageId: MessageId;
  attachmentGeneration: number;
  audioAttachmentGeneration: number;
  abortController: AbortController;
}
