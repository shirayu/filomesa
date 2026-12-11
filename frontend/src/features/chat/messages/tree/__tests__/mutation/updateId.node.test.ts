import { describe, expect, it } from "vitest";
import { createTestMessage, testMessageId } from "@/features/chat/test-utils";
import { createInvalidPayload } from "@/test/utils/raw-boundary";
import { buildMessageId } from "@/test/utils/semantic-type-builders";
import type { Message } from "@/types/chat";
import type { MessageId } from "@/types/semantic-types.gen";
import { buildChatTreeFromMessages } from "../../builders";
import { updateMessageIdInTree } from "../../mutation";

describe("updateMessageIdInTree", () => {
  it("should update message ID and maintain tree structure", () => {
    const messages: Message[] = [
      createTestMessage({
        id: "temp-1",
        role: "user",
        parts: [{ type: "text", text: "Hello" }],
        parent_chat_message_id: null,
        created_at: "2024-01-01T00:00:00Z",
      }),
    ];
    const tree = buildChatTreeFromMessages(messages);

    const result = updateMessageIdInTree(tree, testMessageId("temp-1"), buildMessageId("real-1"));

    expect(result.nodeMap.has(testMessageId("temp-1"))).toBe(false);
    expect(result.nodeMap.has(buildMessageId("real-1"))).toBe(true);
    expect(result.roots[0].message.id).toBe(buildMessageId("real-1"));
  });

  it("should update parent_chat_message_id in children", () => {
    const messages: Message[] = [
      createTestMessage({
        id: "temp-1",
        role: "user",
        parts: [{ type: "text", text: "Hello" }],
        parent_chat_message_id: null,
        created_at: "2024-01-01T00:00:00Z",
      }),
      createTestMessage({
        id: "2",
        role: "assistant",
        parts: [{ type: "text", text: "Hi" }],
        parent_chat_message_id: "temp-1",
        created_at: "2024-01-01T00:00:01Z",
      }),
    ];
    const tree = buildChatTreeFromMessages(messages);

    const result = updateMessageIdInTree(tree, testMessageId("temp-1"), buildMessageId("real-1"));

    const childNode = result.nodeMap.get(testMessageId("2"));
    expect(childNode?.message.parent_chat_message_id).toBe(buildMessageId("real-1"));
  });

  it("should return original tree if old ID not found", () => {
    const messages: Message[] = [
      createTestMessage({
        id: "1",
        role: "user",
        parts: [{ type: "text", text: "Hello" }],
        parent_chat_message_id: null,
        created_at: "2024-01-01T00:00:00Z",
      }),
    ];
    const tree = buildChatTreeFromMessages(messages);

    const result = updateMessageIdInTree(tree, buildMessageId("nonexistent"), buildMessageId("new-id"));

    expect(result).toBe(tree);
  });

  it("should return original tree if IDs are the same", () => {
    const messages: Message[] = [
      createTestMessage({
        id: "1",
        role: "user",
        parts: [{ type: "text", text: "Hello" }],
        parent_chat_message_id: null,
        created_at: "2024-01-01T00:00:00Z",
      }),
    ];
    const tree = buildChatTreeFromMessages(messages);

    const result = updateMessageIdInTree(tree, testMessageId("1"), testMessageId("1"));

    expect(result).toBe(tree);
  });

  it("should update all descendants parent references", () => {
    const messages: Message[] = [
      createTestMessage({
        id: "temp-1",
        role: "user",
        parts: [{ type: "text", text: "Hello" }],
        parent_chat_message_id: null,
        created_at: "2024-01-01T00:00:00Z",
      }),
      createTestMessage({
        id: "2",
        role: "assistant",
        parts: [{ type: "text", text: "Hi" }],
        parent_chat_message_id: "temp-1",
        created_at: "2024-01-01T00:00:01Z",
      }),
      createTestMessage({
        id: "3",
        role: "user",
        parts: [{ type: "text", text: "Thanks" }],
        parent_chat_message_id: "2",
        created_at: "2024-01-01T00:00:02Z",
      }),
    ];
    const tree = buildChatTreeFromMessages(messages);

    const result = updateMessageIdInTree(tree, testMessageId("temp-1"), buildMessageId("real-1"));

    const childNode = result.nodeMap.get(testMessageId("2"));
    expect(childNode?.message.parent_chat_message_id).toBe(buildMessageId("real-1"));
    const grandchildNode = result.nodeMap.get(testMessageId("3"));
    expect(grandchildNode?.message.parent_chat_message_id).toBe(testMessageId("2"));
  });

  it("rejects an empty replacement ID", () => {
    const messages: Message[] = [
      createTestMessage({
        id: "old-id",
        role: "user",
        parts: [{ type: "text", text: "Hello" }],
        parent_chat_message_id: null,
        created_at: "2024-01-01T00:00:00Z",
      }),
    ];
    const tree = buildChatTreeFromMessages(messages);

    expect(() => updateMessageIdInTree(tree, testMessageId("old-id"), createInvalidPayload<MessageId>(""))).toThrow(
      "Duplicate or empty",
    );
  });

  it("rejects promoting an ID already used by another node", () => {
    const tree = buildChatTreeFromMessages([
      createTestMessage({ id: "old-id", role: "user" }),
      createTestMessage({ id: "existing-id", role: "user" }),
    ]);

    expect(() => updateMessageIdInTree(tree, testMessageId("old-id"), testMessageId("existing-id"))).toThrow(
      "Duplicate or empty",
    );
  });

  it("only rewrites descendants that directly reference the old id", () => {
    const messages: Message[] = [
      createTestMessage({
        id: "old-root",
        role: "user",
        parts: [{ type: "text", text: "Hello" }],
        parent_chat_message_id: null,
        created_at: "2024-01-01T00:00:00Z",
      }),
      createTestMessage({
        id: "child",
        role: "assistant",
        parts: [{ type: "text", text: "Hi" }],
        parent_chat_message_id: "old-root",
        created_at: "2024-01-01T00:00:01Z",
      }),
      createTestMessage({
        id: "grandchild",
        role: "user",
        parts: [{ type: "text", text: "Thanks" }],
        parent_chat_message_id: "child",
        created_at: "2024-01-01T00:00:02Z",
      }),
    ];
    const tree = buildChatTreeFromMessages(messages);

    const result = updateMessageIdInTree(tree, testMessageId("old-root"), buildMessageId("new-root"));

    expect(result.nodeMap.get(testMessageId("child"))?.message.parent_chat_message_id).toBe(buildMessageId("new-root"));
    expect(result.nodeMap.get(testMessageId("grandchild"))?.message.parent_chat_message_id).toBe(
      testMessageId("child"),
    );
  });
});
