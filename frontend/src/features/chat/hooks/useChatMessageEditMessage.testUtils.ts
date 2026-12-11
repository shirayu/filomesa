import { buildMessageId, buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import type { Message } from "@/types/chat";

export const makeMessage = (
  id: string,
  role: Message["role"],
  text: string,
  parentChatMessageId: string | null = null,
  index = 0,
): Message => ({
  id: buildMessageId(id),
  role,
  parts: [{ type: "text", text }],
  session_id: buildSessionId("session-1"),
  user_id: buildUserId("user-1"),
  parent_chat_message_id: parentChatMessageId ? buildMessageId(parentChatMessageId) : null,
  created_at: `2024-01-01T00:00:0${index}Z`,
  generation_request: null,
  generation_result: null,
  generation_telemetry: null,
  isStreaming: false,
});
