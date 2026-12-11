import { createEmptyChatTree } from "@/features/chat/messages/tree";
import { buildMessageId } from "@/test/utils/semantic-type-builders";
import type { ChatTree, Message } from "@/types/chat";

export const createMockMessage = (overrides?: Partial<Message>): Message => ({
  id: buildMessageId("msg-1"),
  role: "user",
  parts: [{ type: "text", text: "Test message" }],
  session_id: null,
  user_id: null,
  parent_chat_message_id: null,
  created_at: new Date().toISOString(),
  generation_request: null,
  generation_result: null,
  generation_telemetry: null,
  ...overrides,
});

export const createMockChatTree = (): ChatTree => createEmptyChatTree();
