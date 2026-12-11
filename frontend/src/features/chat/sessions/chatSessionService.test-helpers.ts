import { testLabelToUuid } from "@/test/utils/semantic-type-builders";
import type { Message } from "@/types/chat";
import { parseMessageId, parseSessionId, parseUserId } from "@/types/semantic-types.gen";

export const baseTimestamp = "2024-01-01T00:00:00Z";

const parseOrBuildMessageId = (value: string) => {
  try {
    return parseMessageId(value);
  } catch {
    return parseMessageId(testLabelToUuid(value));
  }
};

const parseOrBuildSessionId = (value: string) => {
  try {
    return parseSessionId(value);
  } catch {
    return parseSessionId(testLabelToUuid(value));
  }
};

const parseOrBuildUserId = (value: string) => {
  try {
    return parseUserId(value);
  } catch {
    return parseUserId(testLabelToUuid(value));
  }
};

export const testMessageId = (label: string) => parseOrBuildMessageId(label);

type TestBuildMessageOverrides = Omit<Partial<Message>, "id" | "session_id" | "user_id" | "parent_chat_message_id"> & {
  text?: string;
  id?: string;
  session_id?: string | null;
  user_id?: string | null;
  parent_chat_message_id?: string | null;
};

export const buildMessage = (overrides: TestBuildMessageOverrides = {}): Message => {
  const {
    text = "Hello",
    id = "message-id",
    role = "user",
    parts = [{ type: "text", text }],
    session_id = "session-1",
    user_id = "user-1",
    parent_chat_message_id = null,
    created_at = baseTimestamp,
    generation_request = undefined,
    generation_result = undefined,
    generation_telemetry = undefined,
    isStreaming = false,
    continuation_source_message_id = undefined,
    edited_source_message_id = undefined,
  } = overrides;

  const message: Message = {
    id: testMessageId(id),
    role,
    parts,
    session_id: session_id ? parseOrBuildSessionId(session_id) : null,
    user_id: user_id ? parseOrBuildUserId(user_id) : null,
    parent_chat_message_id: parent_chat_message_id ? parseOrBuildMessageId(parent_chat_message_id) : null,
    created_at,
    generation_request,
    generation_result,
    generation_telemetry,
    isStreaming,
  };

  if (continuation_source_message_id !== undefined) {
    message.continuation_source_message_id = continuation_source_message_id;
  }
  if (edited_source_message_id !== undefined) {
    message.edited_source_message_id = edited_source_message_id;
  }

  return message;
};
