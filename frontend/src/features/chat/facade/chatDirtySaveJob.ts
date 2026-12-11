import type { ChatBoundaryKey } from "@/features/chat/shared/chatBoundaryKey";
import type { Message } from "@/types/chat";
import type { MessageId, SaveSequence, SessionId } from "@/types/semantic-types.gen";
import type { CreateChatSessionSaveRequest } from "../sessions/savePayload";

export interface DirtySaveJob {
  saveSequence: SaveSequence;
  boundaryKey: ChatBoundaryKey;
  request: CreateChatSessionSaveRequest;
  messages: Message[];
  activeMessageId: MessageId | null;
  sessionId: SessionId | undefined;
  generationVersion: number;
  attemptCount: number;
  lastError: unknown;
  isOffline: boolean;
  onlineAutoRetryAttempted: boolean;
}

export const isOfflineError = () => typeof navigator !== "undefined" && navigator.onLine === false;
