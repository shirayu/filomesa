import { describe, expect, it } from "vitest";
import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import { createTestApiMessage, testMessageId } from "@/features/chat/test-utils";
import { messageFromResponse } from "../../normalize";

describe("messageFromResponse", () => {
  it("should convert API response to Message", () => {
    const response = createTestApiMessage({
      id: "msg-1",
      role: "user" as const,
      text: "Hello",
      created_at: "2023-01-01T00:00:00Z",
    });
    const message = messageFromResponse(response);
    expect(message.id).toBe(testMessageId("msg-1"));
    expect(message.role).toBe("user");
    expect(extractDisplayText(message)).toBe("Hello");
    expect(message.isStreaming).toBe(false);
  });

  it("should preserve generation fields from response", () => {
    const response = createTestApiMessage({
      id: "msg-1",
      role: "assistant" as const,
      text: "Hi",
      created_at: "2023-01-01T00:00:00Z",
      generation_request: { model: "gpt-4" },
      generation_result: { finish_reason: "stop" },
    });
    const message = messageFromResponse(response);
    expect(message.generation_request).toEqual(response.generation_request);
    expect(message.generation_result).toEqual(response.generation_result);
  });
});
