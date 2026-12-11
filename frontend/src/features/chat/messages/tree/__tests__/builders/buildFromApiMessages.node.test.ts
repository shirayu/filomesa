import { describe, expect, it } from "vitest";
import { createTestApiMessage, testMessageId } from "@/features/chat/test-utils";
import { createInvalidPayload } from "@/test/utils/raw-boundary";
import type { ChatMessageResponse } from "@/types/api/types.gen";
import { buildChatTreeFromApiMessages } from "../../builders";

describe("buildChatTreeFromApiMessages", () => {
  it("should return empty tree for empty array", () => {
    const tree = buildChatTreeFromApiMessages([]);
    expect(tree.roots).toEqual([]);
    expect(tree.nodeMap.size).toBe(0);
  });

  it("should return empty tree for null input", () => {
    const tree = buildChatTreeFromApiMessages(createInvalidPayload<ChatMessageResponse[]>(null));
    expect(tree.roots).toEqual([]);
    expect(tree.nodeMap.size).toBe(0);
  });

  it("should build tree with single root message", () => {
    const messages: ChatMessageResponse[] = [
      createTestApiMessage({
        id: "msg-1",
        role: "user",
        text: "Hello",
        created_at: "2023-01-01T00:00:00Z",
      }),
    ];
    const tree = buildChatTreeFromApiMessages(messages);
    expect(tree.roots).toHaveLength(1);
    expect(tree.roots[0].message.id).toBe(testMessageId("msg-1"));
    expect(tree.nodeMap.size).toBe(1);
    expect(tree.nodeMap.get(testMessageId("msg-1"))).toBe(tree.roots[0]);
  });

  it("should build tree with parent-child relationship", () => {
    const messages: ChatMessageResponse[] = [
      createTestApiMessage({
        id: "msg-1",
        role: "user",
        text: "Hello",
        created_at: "2023-01-01T00:00:00Z",
      }),
      createTestApiMessage({
        id: "msg-2",
        role: "assistant",
        text: "Hi",
        created_at: "2023-01-01T00:01:00Z",
        parent_chat_message_id: "msg-1",
      }),
    ];
    const tree = buildChatTreeFromApiMessages(messages);
    expect(tree.roots).toHaveLength(1);
    expect(tree.roots[0].message.id).toBe(testMessageId("msg-1"));
    expect(tree.roots[0].children).toHaveLength(1);
    expect(tree.roots[0].children[0].message.id).toBe(testMessageId("msg-2"));
    expect(tree.nodeMap.size).toBe(2);
  });

  it("should build tree with multiple roots", () => {
    const messages: ChatMessageResponse[] = [
      createTestApiMessage({
        id: "msg-1",
        role: "user",
        text: "Hello",
        created_at: "2023-01-01T00:00:00Z",
      }),
      createTestApiMessage({
        id: "msg-2",
        role: "user",
        text: "Hi",
        created_at: "2023-01-01T00:01:00Z",
      }),
    ];
    const tree = buildChatTreeFromApiMessages(messages);
    expect(tree.roots).toHaveLength(2);
    expect(tree.roots[0].message.id).toBe(testMessageId("msg-1"));
    expect(tree.roots[1].message.id).toBe(testMessageId("msg-2"));
  });

  it("should handle orphaned messages with missing parent", () => {
    const messages: ChatMessageResponse[] = [
      createTestApiMessage({
        id: "msg-1",
        role: "user",
        text: "Hello",
        created_at: "2023-01-01T00:00:00Z",
        parent_chat_message_id: "missing-parent",
      }),
    ];
    const tree = buildChatTreeFromApiMessages(messages);
    expect(tree.roots).toHaveLength(1);
    expect(tree.roots[0].message.id).toBe(testMessageId("msg-1"));
  });

  it("should build complex tree with branches", () => {
    const messages: ChatMessageResponse[] = [
      createTestApiMessage({
        id: "msg-1",
        role: "user",
        text: "Hello",
        created_at: "2023-01-01T00:00:00Z",
      }),
      createTestApiMessage({
        id: "msg-2",
        role: "assistant",
        text: "Hi there",
        created_at: "2023-01-01T00:01:00Z",
        parent_chat_message_id: "msg-1",
      }),
      createTestApiMessage({
        id: "msg-3",
        role: "assistant",
        text: "Hello!",
        created_at: "2023-01-01T00:01:30Z",
        parent_chat_message_id: "msg-1",
      }),
      createTestApiMessage({
        id: "msg-4",
        role: "user",
        text: "Thanks",
        created_at: "2023-01-01T00:02:00Z",
        parent_chat_message_id: "msg-2",
      }),
    ];
    const tree = buildChatTreeFromApiMessages(messages);
    expect(tree.roots).toHaveLength(1);
    expect(tree.roots[0].children).toHaveLength(2);
    expect(tree.roots[0].children[0].children).toHaveLength(1);
    expect(tree.nodeMap.size).toBe(4);
  });

  it("should convert API messages to normalized Message format", () => {
    const messages: ChatMessageResponse[] = [
      createTestApiMessage({
        id: "msg-1",
        role: "user",
        text: "Hello",
        created_at: "2023-01-01T00:00:00Z",
      }),
    ];
    const tree = buildChatTreeFromApiMessages(messages);
    expect(tree.roots[0].message.isStreaming).toBe(false);
  });

  it("should preserve generation fields from API response", () => {
    const messages: ChatMessageResponse[] = [
      createTestApiMessage({
        id: "msg-1",
        role: "assistant",
        text: "Hello",
        created_at: "2023-01-01T00:00:00Z",
        generation_request: { model: "gpt-4" },
        generation_result: { finish_reason: "stop" },
      }),
    ];
    const tree = buildChatTreeFromApiMessages(messages);
    expect(tree.roots[0].message.generation_request).toEqual({ model: "gpt-4" });
    expect(tree.roots[0].message.generation_result).toEqual({ finish_reason: "stop" });
  });

  it("should handle deep nesting", () => {
    const messages: ChatMessageResponse[] = [
      createTestApiMessage({
        id: "msg-1",
        role: "user",
        text: "Level 1",
        created_at: "2023-01-01T00:00:00Z",
      }),
      createTestApiMessage({
        id: "msg-2",
        role: "assistant",
        text: "Level 2",
        created_at: "2023-01-01T00:01:00Z",
        parent_chat_message_id: "msg-1",
      }),
      createTestApiMessage({
        id: "msg-3",
        role: "user",
        text: "Level 3",
        created_at: "2023-01-01T00:02:00Z",
        parent_chat_message_id: "msg-2",
      }),
      createTestApiMessage({
        id: "msg-4",
        role: "assistant",
        text: "Level 4",
        created_at: "2023-01-01T00:03:00Z",
        parent_chat_message_id: "msg-3",
      }),
    ];
    const tree = buildChatTreeFromApiMessages(messages);
    expect(tree.roots).toHaveLength(1);
    expect(tree.roots[0].children[0].children[0].children).toHaveLength(1);
    expect(tree.roots[0].children[0].children[0].children[0].message.id).toBe(testMessageId("msg-4"));
  });

  it("should handle unordered messages correctly", () => {
    // Messages not in creation order
    const messages: ChatMessageResponse[] = [
      createTestApiMessage({
        id: "msg-3",
        role: "user",
        text: "Third",
        created_at: "2023-01-01T00:02:00Z",
        parent_chat_message_id: "msg-2",
      }),
      createTestApiMessage({
        id: "msg-1",
        role: "user",
        text: "First",
        created_at: "2023-01-01T00:00:00Z",
      }),
      createTestApiMessage({
        id: "msg-2",
        role: "assistant",
        text: "Second",
        created_at: "2023-01-01T00:01:00Z",
        parent_chat_message_id: "msg-1",
      }),
    ];
    const tree = buildChatTreeFromApiMessages(messages);
    expect(tree.roots).toHaveLength(1);
    expect(tree.roots[0].message.id).toBe(testMessageId("msg-1"));
    expect(tree.roots[0].children[0].message.id).toBe(testMessageId("msg-2"));
    expect(tree.roots[0].children[0].children[0].message.id).toBe(testMessageId("msg-3"));
  });

  it("should handle multiple branches from same parent", () => {
    const messages: ChatMessageResponse[] = [
      createTestApiMessage({
        id: "msg-1",
        role: "user",
        text: "Root",
        created_at: "2023-01-01T00:00:00Z",
      }),
      createTestApiMessage({
        id: "msg-2",
        role: "assistant",
        text: "Branch A",
        created_at: "2023-01-01T00:01:00Z",
        parent_chat_message_id: "msg-1",
      }),
      createTestApiMessage({
        id: "msg-3",
        role: "assistant",
        text: "Branch B",
        created_at: "2023-01-01T00:01:30Z",
        parent_chat_message_id: "msg-1",
      }),
      createTestApiMessage({
        id: "msg-4",
        role: "assistant",
        text: "Branch C",
        created_at: "2023-01-01T00:02:00Z",
        parent_chat_message_id: "msg-1",
      }),
    ];
    const tree = buildChatTreeFromApiMessages(messages);
    expect(tree.roots).toHaveLength(1);
    expect(tree.roots[0].children).toHaveLength(3);
    expect(tree.roots[0].children[0].message.id).toBe(testMessageId("msg-2"));
    expect(tree.roots[0].children[1].message.id).toBe(testMessageId("msg-3"));
    expect(tree.roots[0].children[2].message.id).toBe(testMessageId("msg-4"));
  });

  it("rejects an API message without an ID", () => {
    const message = createInvalidPayload<ChatMessageResponse>({
      ...createTestApiMessage({ id: "missing-id", role: "user", text: "missing" }),
      id: null,
    });

    expect(() => buildChatTreeFromApiMessages([message])).toThrow("non-empty ID");
  });

  it("rejects duplicate API message IDs", () => {
    const first = createTestApiMessage({ id: "duplicate", role: "user", text: "first" });
    const second = createTestApiMessage({ id: "duplicate", role: "assistant", text: "second" });

    expect(() => buildChatTreeFromApiMessages([first, second])).toThrow("Duplicate chat tree message ID");
  });
});
