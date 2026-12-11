import { describe, expect, it } from "vitest";
import { createTestMessage } from "@/features/chat/test-utils";
import { createInvalidPayload } from "@/test/utils/raw-boundary";
import type { Message } from "@/types/chat";
import { compareTimestamps } from "../../normalize";

describe("compareTimestamps", () => {
  it("should return negative when first is earlier", () => {
    const first: Message = createTestMessage({
      id: "msg-1",
      role: "user",
      parts: [{ type: "text", text: "Hello" }],
      created_at: "2023-01-01T00:00:00Z",
    });
    const second: Message = createTestMessage({
      id: "msg-2",
      role: "assistant",
      parts: [{ type: "text", text: "Hi" }],
      created_at: "2023-01-01T00:01:00Z",
    });
    expect(compareTimestamps(first, second)).toBeLessThan(0);
  });

  it("should return positive when first is later", () => {
    const first: Message = createTestMessage({
      id: "msg-1",
      role: "user",
      parts: [{ type: "text", text: "Hello" }],
      created_at: "2023-01-01T00:01:00Z",
    });
    const second: Message = createTestMessage({
      id: "msg-2",
      role: "assistant",
      parts: [{ type: "text", text: "Hi" }],
      created_at: "2023-01-01T00:00:00Z",
    });
    expect(compareTimestamps(first, second)).toBeGreaterThan(0);
  });

  it("should return 0 when timestamps are equal", () => {
    const timestamp = "2023-01-01T00:00:00Z";
    const first: Message = createTestMessage({
      id: "msg-1",
      role: "user",
      parts: [{ type: "text", text: "Hello" }],
      created_at: timestamp,
    });
    const second: Message = createTestMessage({
      id: "msg-2",
      role: "assistant",
      parts: [{ type: "text", text: "Hi" }],
      created_at: timestamp,
    });
    expect(compareTimestamps(first, second)).toBe(0);
  });

  it("should handle messages without timestamps", () => {
    const first: Message = createTestMessage({
      id: "msg-1",
      role: "user",
      parts: [{ type: "text", text: "Hello" }],
      created_at: createInvalidPayload<string>(null),
    });
    const second: Message = createTestMessage({
      id: "msg-2",
      role: "assistant",
      parts: [{ type: "text", text: "Hi" }],
      created_at: createInvalidPayload<string>(null),
    });
    expect(compareTimestamps(first, second)).toBe(0);
  });

  it("should treat missing timestamp as 0", () => {
    const first: Message = createTestMessage({
      id: "msg-1",
      role: "user",
      parts: [{ type: "text", text: "Hello" }],
      created_at: createInvalidPayload<string>(null),
    });
    const second: Message = createTestMessage({
      id: "msg-2",
      role: "assistant",
      parts: [{ type: "text", text: "Hi" }],
      created_at: "2023-01-01T00:00:00Z",
    });
    expect(compareTimestamps(first, second)).toBeLessThan(0);
  });
});
