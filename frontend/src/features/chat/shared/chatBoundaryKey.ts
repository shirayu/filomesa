import { type ChatBoundaryKey, type SessionId, trustedChatBoundaryKey } from "@/types/semantic-types.gen";

export type { ChatBoundaryKey };

const PREFIX = "chat-boundary";

const toChatBoundaryKey = (value: `chat-boundary:${string}`): ChatBoundaryKey => trustedChatBoundaryKey(value);

export const CHAT_BOUNDARY_KEYS = {
  empty: toChatBoundaryKey(`${PREFIX}:empty`),
  temp: toChatBoundaryKey(`${PREFIX}:temp`),
  new: toChatBoundaryKey(`${PREFIX}:new`),
} as const;

export const createSessionChatBoundaryKey = (sessionId: SessionId): ChatBoundaryKey =>
  toChatBoundaryKey(`${PREFIX}:session:${sessionId}`);

export const createChatBoundaryKeyForSessionState = ({
  isTempMode,
  currentSessionId,
}: {
  isTempMode: boolean;
  currentSessionId?: SessionId;
}): ChatBoundaryKey => {
  if (currentSessionId) {
    return createSessionChatBoundaryKey(currentSessionId);
  }
  return isTempMode ? CHAT_BOUNDARY_KEYS.temp : CHAT_BOUNDARY_KEYS.new;
};
