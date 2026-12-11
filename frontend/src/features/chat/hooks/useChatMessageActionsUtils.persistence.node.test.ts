import { describe, expect, it, vi } from "vitest";
import { buildMessageId, buildPartId, buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import type { Message } from "@/types/chat";
import {
  applySavedCanonicalMessage,
  buildContinuedAssistantMessage,
  findUniqueSavedCanonicalMessage,
} from "./useChatMessageActionsUtils";

const createMessage = (overrides: Partial<Message>): Message => ({
  id: buildMessageId("message-id"),
  role: "user",
  parts: [{ type: "text", text: "content" }],
  session_id: buildSessionId("session-1"),
  user_id: buildUserId("user-1"),
  parent_chat_message_id: null,
  created_at: "2026-02-20T00:00:00Z",
  generation_request: null,
  generation_result: null,
  generation_telemetry: null,
  isStreaming: false,
  ...overrides,
});

describe("buildContinuedAssistantMessage", () => {
  it("keeps continuation provider text without copying generation metadata", () => {
    const source = createMessage({
      id: buildMessageId("assistant-1"),
      role: "assistant",
      parent_chat_message_id: buildMessageId("user-1"),
      created_at: "2026-02-20T00:01:00Z",
      parts: [{ id: buildPartId("answer-part-old"), type: "text", text: "partial answer" }],
      generation_request: { model: "gpt-4.1" },
      generation_result: { finish_reason: "length" },
      generation_telemetry: {
        part_telemetry: {
          "answer-part-old": {
            source: "assistant",
            generated_started_at: "2026-02-20T00:00:01Z",
            generated_completed_at: "2026-02-20T00:00:02Z",
          },
        },
      },
    });

    const continued = buildContinuedAssistantMessage(source, "partial answer edited");

    expect(continued).toMatchObject({
      id: buildMessageId("assistant-1"),
      role: "assistant",
      parent_chat_message_id: buildMessageId("user-1"),
      parts: [{ type: "text", text: "partial answer edited" }],
      created_at: "2026-02-20T00:01:00Z",
    });
    expect(continued.generation_request).toBeUndefined();
    expect(continued.generation_result).toBeUndefined();
    expect(continued.generation_telemetry).toBeUndefined();
  });
});

describe("applySavedCanonicalMessage", () => {
  it("applies saved canonical message by stable key even when order differs", () => {
    const applyCanonicalMessage = vi.fn();
    const siblingMessage = createMessage({
      id: buildMessageId("temp-1"),
      parts: [{ type: "text", text: "edited" }],
      created_at: "2026-02-20T00:01:00Z",
    });
    const savedMessages = [
      createMessage({
        id: buildMessageId("db-root"),
        parts: [{ type: "text", text: "root" }],
        created_at: "2026-02-20T00:00:00Z",
      }),
      createMessage({
        id: buildMessageId("db-temp-1"),
        parts: [{ type: "text", text: "edited" }],
        created_at: "2026-02-20T00:01:00Z",
      }),
    ];

    const result = applySavedCanonicalMessage(siblingMessage, savedMessages, applyCanonicalMessage);

    expect(result).toEqual(savedMessages[1]);
    expect(applyCanonicalMessage).toHaveBeenCalledWith(buildMessageId("temp-1"), savedMessages[1]);
  });

  it("skips update when key candidates are duplicated", () => {
    const applyCanonicalMessage = vi.fn();
    const siblingMessage = createMessage({
      id: buildMessageId("temp-1"),
      parts: [{ type: "text", text: "edited" }],
      created_at: "2026-02-20T00:01:00Z",
    });
    const duplicatedSaved = createMessage({
      id: buildMessageId("db-temp-1-a"),
      parts: [{ type: "text", text: "edited" }],
      created_at: "2026-02-20T00:01:00Z",
    });
    const savedMessages = [duplicatedSaved, { ...duplicatedSaved, id: buildMessageId("db-temp-1-b") }];

    const result = applySavedCanonicalMessage(siblingMessage, savedMessages, applyCanonicalMessage);

    expect(result).toEqual(siblingMessage);
    expect(applyCanonicalMessage).not.toHaveBeenCalled();
  });
});

describe("findUniqueSavedCanonicalMessage", () => {
  it.each([
    ["no candidates", []],
    ["duplicated candidates", ["canonical-a", "canonical-b"]],
  ])("returns null for %s", (_caseName, ids) => {
    const targetMessage = createMessage({ id: buildMessageId("optimistic") });
    const savedMessages = ids.map((id) => createMessage({ id: buildMessageId(id) }));

    expect(findUniqueSavedCanonicalMessage(targetMessage, savedMessages)).toBeNull();
  });
});
