import { testLabelToUuid } from "@/test/utils/semantic-type-builders";
import type { Message } from "@/types/chat";
import { parseMessageId, parseSessionId, parseUserId } from "@/types/semantic-types.gen";

export const baseTimestamp = "2024-01-01T00:00:00Z";

const testMessageId = (label: string) => parseMessageId(testLabelToUuid(label));

type TestBuildMessageOverrides = Omit<Partial<Message>, "id" | "session_id" | "user_id" | "parent_chat_message_id"> & {
  text?: string;
  id?: string;
  session_id?: string | null;
  user_id?: string | null;
  parent_chat_message_id?: string | null;
};

export const buildMessage = (overrides: TestBuildMessageOverrides = {}): Message => {
  const { text, ...rest } = overrides;
  const resolvedText = text ?? "Sample content";

  let sessionId = null;
  if (rest.session_id === undefined) {
    sessionId = parseSessionId("00000000-0000-4000-8000-000000000001");
  } else if (rest.session_id) {
    sessionId = parseSessionId(testLabelToUuid(rest.session_id));
  }

  let userId = null;
  if (rest.user_id === undefined) {
    userId = parseUserId(testLabelToUuid("user-1"));
  } else if (rest.user_id) {
    userId = parseUserId(testLabelToUuid(rest.user_id));
  }

  return {
    id: testMessageId(rest.id ?? "message-id"),
    role: rest.role ?? "user",
    parts: rest.parts ?? [{ type: "text", text: resolvedText }],
    session_id: sessionId,
    user_id: userId,
    parent_chat_message_id: rest.parent_chat_message_id ? testMessageId(rest.parent_chat_message_id) : null,
    created_at: rest.created_at === undefined ? baseTimestamp : rest.created_at,
    generation_request: rest.generation_request ?? undefined,
    generation_result: rest.generation_result ?? undefined,
    generation_telemetry: rest.generation_telemetry ?? undefined,
    isStreaming: rest.isStreaming ?? false,
  };
};

export const createMockMessages = (): Message[] => [
  buildMessage({
    id: "msg-1",
    role: "user",
    parts: [{ type: "text", text: "What is the capital of France?" }],
    parent_chat_message_id: null,
  }),
  buildMessage({
    id: "msg-2",
    role: "assistant",
    parts: [{ type: "text", text: "The capital of France is Paris." }],
    parent_chat_message_id: "msg-1",
  }),
];
