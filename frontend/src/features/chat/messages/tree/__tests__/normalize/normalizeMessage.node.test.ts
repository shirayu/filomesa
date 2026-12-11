import { describe, expect, it } from "vitest";
import { createTestMessage } from "@/features/chat/test-utils";
import type { Message } from "@/types/chat";
import { normalizeMessage } from "../../normalize";

describe("normalizeMessage", () => {
  it("should set isStreaming to false if undefined", () => {
    const message: Message = createTestMessage({
      id: "msg-1",
      role: "user",
      parts: [{ type: "text", text: "Hello" }],
      created_at: "2023-01-01T00:00:00Z",
    });
    const normalized = normalizeMessage(message);
    expect(normalized.isStreaming).toBe(false);
  });

  it("should preserve existing isStreaming value", () => {
    const message: Message = createTestMessage({
      id: "msg-1",
      role: "user",
      parts: [{ type: "text", text: "Hello" }],
      created_at: "2023-01-01T00:00:00Z",
      isStreaming: true,
    });
    const normalized = normalizeMessage(message);
    expect(normalized.isStreaming).toBe(true);
  });

  it("should preserve generation fields by spread", () => {
    const message: Message = createTestMessage({
      id: "msg-1",
      role: "assistant",
      parts: [{ type: "text", text: "Hi" }],
      created_at: "2023-01-01T00:00:00Z",
      generation_request: { model: "gpt-4" },
      generation_result: { finish_reason: "stop" },
    });
    const normalized = normalizeMessage(message);
    expect(normalized.generation_request).toEqual(message.generation_request);
    expect(normalized.generation_result).toEqual(message.generation_result);
  });

  it("should preserve null generation_request", () => {
    const message: Message = createTestMessage({
      id: "msg-1",
      role: "assistant",
      parts: [{ type: "text", text: "Hi" }],
      created_at: "2023-01-01T00:00:00Z",
      generation_request: null,
    });
    const normalized = normalizeMessage(message);
    expect(normalized.generation_request).toBeNull();
  });
});
