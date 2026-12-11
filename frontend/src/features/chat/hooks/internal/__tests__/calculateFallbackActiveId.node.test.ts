import { describe, expect, it } from "vitest";
import { buildChatTreeFromMessages } from "@/features/chat/messages/tree";
import { buildMessageId, buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import type { Message } from "@/types/chat";
import { calculateFallbackActiveId } from "../chatStateHelpers";

describe("calculateFallbackActiveId", () => {
  it("should return sibling when deleting a message with siblings", () => {
    // Scenario: user -> assistant1, assistant2 (siblings)
    // Delete assistant2 -> should return assistant1
    const messages: Message[] = [
      {
        id: buildMessageId("user-1"),
        role: "user",
        parts: [{ type: "text", text: "Hello" }],
        session_id: buildSessionId("session-1"),
        user_id: buildUserId("user-1"),
        parent_chat_message_id: null,
        created_at: "2024-01-01T00:00:00Z",
      },
      {
        id: buildMessageId("assistant-1"),
        role: "assistant",
        parts: [{ type: "text", text: "Response 1" }],
        session_id: buildSessionId("session-1"),
        user_id: buildUserId("user-1"),
        parent_chat_message_id: buildMessageId("user-1"),
        created_at: "2024-01-01T00:00:01Z",
      },
      {
        id: buildMessageId("assistant-2"),
        role: "assistant",
        parts: [{ type: "text", text: "Response 2 (regenerated)" }],
        session_id: buildSessionId("session-1"),
        user_id: buildUserId("user-1"),
        parent_chat_message_id: buildMessageId("user-1"),
        created_at: "2024-01-01T00:00:02Z",
      },
    ];

    const tree = buildChatTreeFromMessages(messages);
    const fallbackId = calculateFallbackActiveId(tree, buildMessageId("assistant-2"));

    // Should return assistant-1 (latest sibling)
    expect(fallbackId).toBe(buildMessageId("assistant-1"));
  });

  it("should return parent when deleting the only child", () => {
    // Scenario: user -> assistant (only child)
    // Delete assistant -> should return user
    const messages: Message[] = [
      {
        id: buildMessageId("user-1"),
        role: "user",
        parts: [{ type: "text", text: "Hello" }],
        session_id: buildSessionId("session-1"),
        user_id: buildUserId("user-1"),
        parent_chat_message_id: null,
        created_at: "2024-01-01T00:00:00Z",
      },
      {
        id: buildMessageId("assistant-1"),
        role: "assistant",
        parts: [{ type: "text", text: "Response" }],
        session_id: buildSessionId("session-1"),
        user_id: buildUserId("user-1"),
        parent_chat_message_id: buildMessageId("user-1"),
        created_at: "2024-01-01T00:00:01Z",
      },
    ];

    const tree = buildChatTreeFromMessages(messages);
    const fallbackId = calculateFallbackActiveId(tree, buildMessageId("assistant-1"));

    // Should return parent (user-1)
    expect(fallbackId).toBe(buildMessageId("user-1"));
  });

  it("should return sibling's leaf when sibling has descendants", () => {
    // Scenario: user -> assistant1 -> user2 -> assistant3
    //               -> assistant2 (to be deleted)
    // Delete assistant2 -> should return assistant3 (latest leaf of sibling)
    const messages: Message[] = [
      {
        id: buildMessageId("user-1"),
        role: "user",
        parts: [{ type: "text", text: "Hello" }],
        session_id: buildSessionId("session-1"),
        user_id: buildUserId("user-1"),
        parent_chat_message_id: null,
        created_at: "2024-01-01T00:00:00Z",
      },
      {
        id: buildMessageId("assistant-1"),
        role: "assistant",
        parts: [{ type: "text", text: "Response 1" }],
        session_id: buildSessionId("session-1"),
        user_id: buildUserId("user-1"),
        parent_chat_message_id: buildMessageId("user-1"),
        created_at: "2024-01-01T00:00:01Z",
      },
      {
        id: buildMessageId("user-2"),
        role: "user",
        parts: [{ type: "text", text: "Follow-up" }],
        session_id: buildSessionId("session-1"),
        user_id: buildUserId("user-1"),
        parent_chat_message_id: buildMessageId("assistant-1"),
        created_at: "2024-01-01T00:00:02Z",
      },
      {
        id: buildMessageId("assistant-3"),
        role: "assistant",
        parts: [{ type: "text", text: "Response 3" }],
        session_id: buildSessionId("session-1"),
        user_id: buildUserId("user-1"),
        parent_chat_message_id: buildMessageId("user-2"),
        created_at: "2024-01-01T00:00:03Z",
      },
      {
        id: buildMessageId("assistant-2"),
        role: "assistant",
        parts: [{ type: "text", text: "Response 2 (regenerated)" }],
        session_id: buildSessionId("session-1"),
        user_id: buildUserId("user-1"),
        parent_chat_message_id: buildMessageId("user-1"),
        created_at: "2024-01-01T00:00:04Z",
      },
    ];

    const tree = buildChatTreeFromMessages(messages);
    const fallbackId = calculateFallbackActiveId(tree, buildMessageId("assistant-2"));

    // Should return assistant-3 (leaf of the sibling branch)
    expect(fallbackId).toBe(buildMessageId("assistant-3"));
  });

  it("should return null when deleting a root message", () => {
    // Scenario: single root message
    const messages: Message[] = [
      {
        id: buildMessageId("user-1"),
        role: "user",
        parts: [{ type: "text", text: "Hello" }],
        session_id: buildSessionId("session-1"),
        user_id: buildUserId("user-1"),
        parent_chat_message_id: null,
        created_at: "2024-01-01T00:00:00Z",
      },
    ];

    const tree = buildChatTreeFromMessages(messages);
    const fallbackId = calculateFallbackActiveId(tree, buildMessageId("user-1"));

    // Should return null (no parent, no siblings)
    expect(fallbackId).toBeNull();
  });
});
