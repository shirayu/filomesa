import { QueryClient } from "@tanstack/react-query";
import { vi } from "vitest";
import { buildMessageId, buildSessionId } from "@/test/utils/semantic-type-builders";
import type { ChatParams, Message } from "@/types/chat";
import { trustedWireModelId } from "@/types/semantic-types.gen";
import { resetChatSaveCoordinatorForTest, seedSessionRevisionForTest } from "../sessions/chatSaveCoordinator";

export const resendUserMessageDefaultProps = {
  selectedModel: trustedWireModelId("gpt-3.5-turbo"),
  chatParams: {
    temperature: 0.7,
    max_tokens: 100,
  } satisfies ChatParams,
  chatPromptConfig: null,
  onSessionGone: vi.fn(),
  queryClient: new QueryClient(),
};

let messageCounter = 0;

export const buildResendMessage = (overrides: Partial<Message> & { text?: string }): Message => {
  const { text, ...rest } = overrides;
  return {
    id: overrides.id ?? buildMessageId(`msg-${messageCounter++}`),
    role: overrides.role ?? "user",
    parts: [{ type: "text", text: text ?? "" }],
    session_id: null,
    user_id: null,
    parent_chat_message_id: null,
    created_at: new Date().toISOString(),
    isStreaming: false,
    ...rest,
  };
};

export const buildResendConversation = () => {
  const userMessage1 = buildResendMessage({
    id: buildMessageId("user-1"),
    role: "user",
    parts: [{ type: "text", text: "First question" }],
    parent_chat_message_id: null,
  });
  const assistantMessage1 = buildResendMessage({
    id: buildMessageId("assistant-1"),
    role: "assistant",
    parts: [{ type: "text", text: "First answer" }],
    parent_chat_message_id: buildMessageId("user-1"),
  });
  const userMessage2 = buildResendMessage({
    id: buildMessageId("user-2"),
    role: "user",
    parts: [{ type: "text", text: "Second question" }],
    parent_chat_message_id: buildMessageId("assistant-1"),
  });
  const assistantMessage2 = buildResendMessage({
    id: buildMessageId("assistant-2"),
    role: "assistant",
    parts: [{ type: "text", text: "Second answer" }],
    parent_chat_message_id: buildMessageId("user-2"),
  });
  return { userMessage1, assistantMessage1, userMessage2, assistantMessage2 };
};

export const resetResendUserMessageTest = () => {
  messageCounter = 0;
  vi.clearAllMocks();
  resetChatSaveCoordinatorForTest();
  seedSessionRevisionForTest(buildSessionId("session-1"), 1);
  vi.spyOn(console, "error").mockImplementation(() => {});
};
