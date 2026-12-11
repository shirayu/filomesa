import { describe, expect, it } from "vitest";
import { createTestMessage, testMessageId } from "@/features/chat/test-utils";
import { createInvalidPayload } from "@/test/utils/raw-boundary";
import type { Message } from "@/types/chat";
import { buildChatTreeFromMessages } from "../../builders";

describe("buildChatTreeFromMessages", () => {
  it("should return empty tree for empty array", () => {
    const tree = buildChatTreeFromMessages([]);
    expect(tree.roots).toEqual([]);
    expect(tree.nodeMap.size).toBe(0);
  });

  it("should return empty tree for null input", () => {
    const tree = buildChatTreeFromMessages(createInvalidPayload<Message[]>(null));
    expect(tree.roots).toEqual([]);
    expect(tree.nodeMap.size).toBe(0);
  });

  it("should build tree with single root message", () => {
    const messages: Message[] = [
      createTestMessage({
        id: "msg-1",
        role: "user",
        parts: [{ type: "text", text: "Hello" }],
        created_at: "2023-01-01T00:00:00Z",
      }),
    ];
    const tree = buildChatTreeFromMessages(messages);
    expect(tree.roots).toHaveLength(1);
    expect(tree.roots[0].message.id).toBe(testMessageId("msg-1"));
    expect(tree.nodeMap.size).toBe(1);
    expect(tree.nodeMap.get(testMessageId("msg-1"))).toBe(tree.roots[0]);
  });

  it("should build tree with parent-child relationship", () => {
    const messages: Message[] = [
      createTestMessage({
        id: "msg-1",
        role: "user",
        parts: [{ type: "text", text: "Hello" }],
        created_at: "2023-01-01T00:00:00Z",
      }),
      createTestMessage({
        id: "msg-2",
        role: "assistant",
        parts: [{ type: "text", text: "Hi" }],
        created_at: "2023-01-01T00:01:00Z",
        parent_chat_message_id: "msg-1",
      }),
    ];
    const tree = buildChatTreeFromMessages(messages);
    expect(tree.roots).toHaveLength(1);
    expect(tree.roots[0].message.id).toBe(testMessageId("msg-1"));
    expect(tree.roots[0].children).toHaveLength(1);
    expect(tree.roots[0].children[0].message.id).toBe(testMessageId("msg-2"));
    expect(tree.nodeMap.size).toBe(2);
  });

  it("should build tree with multiple roots", () => {
    const messages: Message[] = [
      createTestMessage({
        id: "msg-1",
        role: "user",
        parts: [{ type: "text", text: "Hello" }],
        created_at: "2023-01-01T00:00:00Z",
      }),
      createTestMessage({
        id: "msg-2",
        role: "user",
        parts: [{ type: "text", text: "Hi" }],
        created_at: "2023-01-01T00:01:00Z",
      }),
    ];
    const tree = buildChatTreeFromMessages(messages);
    expect(tree.roots).toHaveLength(2);
    expect(tree.roots[0].message.id).toBe(testMessageId("msg-1"));
    expect(tree.roots[1].message.id).toBe(testMessageId("msg-2"));
  });

  it("should handle orphaned messages with missing parent", () => {
    const messages: Message[] = [
      createTestMessage({
        id: "msg-1",
        role: "user",
        parts: [{ type: "text", text: "Hello" }],
        created_at: "2023-01-01T00:00:00Z",
        parent_chat_message_id: "missing-parent",
      }),
    ];
    const tree = buildChatTreeFromMessages(messages);
    expect(tree.roots).toHaveLength(1);
    expect(tree.roots[0].message.id).toBe(testMessageId("msg-1"));
  });

  it("should build complex tree with branches", () => {
    const messages: Message[] = [
      createTestMessage({
        id: "msg-1",
        role: "user",
        parts: [{ type: "text", text: "Hello" }],
        created_at: "2023-01-01T00:00:00Z",
      }),
      createTestMessage({
        id: "msg-2",
        role: "assistant",
        parts: [{ type: "text", text: "Hi there" }],
        created_at: "2023-01-01T00:01:00Z",
        parent_chat_message_id: "msg-1",
      }),
      createTestMessage({
        id: "msg-3",
        role: "assistant",
        parts: [{ type: "text", text: "Hello!" }],
        created_at: "2023-01-01T00:01:30Z",
        parent_chat_message_id: "msg-1",
      }),
      createTestMessage({
        id: "msg-4",
        role: "user",
        parts: [{ type: "text", text: "Thanks" }],
        created_at: "2023-01-01T00:02:00Z",
        parent_chat_message_id: "msg-2",
      }),
    ];
    const tree = buildChatTreeFromMessages(messages);
    expect(tree.roots).toHaveLength(1);
    expect(tree.roots[0].children).toHaveLength(2);
    expect(tree.roots[0].children[0].children).toHaveLength(1);
    expect(tree.nodeMap.size).toBe(4);
  });

  it("should normalize messages during build", () => {
    const messages: Message[] = [
      createTestMessage({
        id: "msg-1",
        role: "user",
        parts: [{ type: "text", text: "Hello" }],
        created_at: "2023-01-01T00:00:00Z",
      }),
    ];
    const tree = buildChatTreeFromMessages(messages);
    expect(tree.roots[0].message.isStreaming).toBe(false);
  });

  it("rejects a message without an ID instead of creating an unindexed root", () => {
    const message = createInvalidPayload<Message>({
      ...createTestMessage({ id: "missing-id", role: "user" }),
      id: null,
    });

    expect(() => buildChatTreeFromMessages([message])).toThrow("non-empty ID");
  });

  it("rejects duplicate message IDs instead of overwriting the node map", () => {
    const first = createTestMessage({ id: "duplicate", role: "user", text: "first" });
    const second = createTestMessage({ id: "duplicate", role: "assistant", text: "second" });

    expect(() => buildChatTreeFromMessages([first, second])).toThrow("Duplicate chat tree message ID");
  });
});
