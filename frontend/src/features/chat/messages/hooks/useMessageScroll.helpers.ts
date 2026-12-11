import {
  CHAT_BOUNDARY_KEYS,
  type ChatBoundaryKey,
  createSessionChatBoundaryKey,
} from "@/features/chat/shared/chatBoundaryKey";
import type { SessionOpenScrollPosition } from "@/types/api/contracts.gen";
import type { Message } from "@/types/chat";
import { type MessageId, type SessionId, trustedChatBoundaryKey } from "@/types/semantic-types.gen";

export const BOTTOM_THRESHOLD = 50;
export const FOLLOW_RESTORE_RETRY_FRAMES = 12;
export const USER_SCROLL_INTENT_WINDOW_MS = 250;

export type MessageScrollOptions = {
  scrollBoundaryKey?: ChatBoundaryKey;
  sessionOpenScrollPosition?: SessionOpenScrollPosition;
  editingMessageId?: MessageId | null;
};

export type SuppressedBoundaryAutoScroll = {
  previousMessageCount: number;
  previousMessageIds: readonly (MessageId | null)[];
  previousBoundaryKey: ChatBoundaryKey;
  nextBoundaryKey: ChatBoundaryKey;
};

export const createSuppressedBoundaryAutoScroll = (
  previousMessages: Message[],
  previousBoundaryKey: ChatBoundaryKey,
  nextBoundaryKey: ChatBoundaryKey,
): SuppressedBoundaryAutoScroll => ({
  previousMessageCount: previousMessages.length,
  previousMessageIds: previousMessages.map((message) => message.id),
  previousBoundaryKey,
  nextBoundaryKey,
});

export const isInitialHistoryHydration = (prevCount: number, messages: Message[]): boolean => {
  const allPersisted = messages.length > 0 && messages.every((m) => m.session_id !== null);
  return prevCount === 0 && messages.length > 0 && allPersisted;
};

export type BoundaryAutoScrollDecision = "hold" | "preserve" | "suppress" | "normal";

const hasSameMessageIdentities = (suppressedBoundary: SuppressedBoundaryAutoScroll, messages: Message[]): boolean =>
  suppressedBoundary.previousMessageIds.length === messages.length &&
  suppressedBoundary.previousMessageIds.every((messageId, index) => messageId === messages[index]?.id);

const isPersistedHistoryForBoundary = (boundaryKey: ChatBoundaryKey, messages: Message[]): boolean =>
  messages.length > 0 &&
  messages.every(
    (message) => message.session_id !== null && createSessionChatBoundaryKey(message.session_id) === boundaryKey,
  );

export const getBoundaryAutoScrollDecision = (
  suppressedBoundary: SuppressedBoundaryAutoScroll,
  messageSessionKey: ChatBoundaryKey,
  messages: Message[],
): BoundaryAutoScrollDecision => {
  if (messages.length === 0) return "hold";

  const sameMessageIdentities = hasSameMessageIdentities(suppressedBoundary, messages);
  const currentMessagesBoundaryKey = getMessageSessionKey(messages);
  if (currentMessagesBoundaryKey === suppressedBoundary.previousBoundaryKey && sameMessageIdentities) {
    return "hold";
  }

  if (!isPersistedHistoryForBoundary(messageSessionKey, messages)) return "normal";
  return sameMessageIdentities ? "preserve" : "suppress";
};

export const getMessageSessionKey = (messages: Message[]): ChatBoundaryKey => {
  if (messages.length === 0) {
    return CHAT_BOUNDARY_KEYS.empty;
  }

  const persistedSessionIds = messages
    .map((message) => message.session_id)
    .filter((sessionId): sessionId is SessionId => sessionId !== null);
  if (persistedSessionIds.length === 0) {
    return CHAT_BOUNDARY_KEYS.temp;
  }

  const uniqueSessionIds = [...new Set(persistedSessionIds)];
  if (uniqueSessionIds.length === 1) {
    return createSessionChatBoundaryKey(uniqueSessionIds[0]!);
  }

  const boundaryKeys = uniqueSessionIds.map(createSessionChatBoundaryKey);
  return trustedChatBoundaryKey(boundaryKeys.sort().join("\u001f"));
};
