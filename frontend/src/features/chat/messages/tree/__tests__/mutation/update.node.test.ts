import { describe, expect, it } from "vitest";
import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import { createTestMessage, testMessageId } from "@/features/chat/test-utils";
import { createInvalidPayload } from "@/test/utils/raw-boundary";
import { buildMessageId } from "@/test/utils/semantic-type-builders";
import type { Message } from "@/types/chat";
import { buildChatTreeFromMessages } from "../../builders";
import { updateMessageInTree } from "../../mutation";
import { getSiblingNodes } from "../../selectors";

describe("updateMessageInTree", () => {
  it("should update message content", () => {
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

    const result = updateMessageInTree(tree, testMessageId("1"), (msg) => ({
      ...msg,
      parts: [{ type: "text", text: "Updated" }],
    }));

    const updatedNode = result.nodeMap.get(testMessageId("1"));
    expect(extractDisplayText(updatedNode!.message)).toBe("Updated");
  });

  it("should return original tree if message not found", () => {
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

    const result = updateMessageInTree(tree, testMessageId("nonexistent"), (msg) => ({
      ...msg,
      parts: [{ type: "text", text: "Updated" }],
    }));

    expect(result).toBe(tree);
  });

  it("should handle ID change in updater", () => {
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

    const result = updateMessageInTree(tree, testMessageId("temp-1"), (msg) => ({
      ...msg,
      id: buildMessageId("real-1"),
    }));

    expect(result.nodeMap.has(testMessageId("temp-1"))).toBe(false);
    expect(result.nodeMap.has(buildMessageId("real-1"))).toBe(true);
    expect(result.roots[0].message.id).toBe(buildMessageId("real-1"));
  });

  it("removes the old nodeMap key when updater replaces the message id", () => {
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

    const result = updateMessageInTree(tree, testMessageId("temp-1"), (msg) => ({
      ...msg,
      id: buildMessageId("cleared"),
    }));

    expect(result.nodeMap.has(testMessageId("temp-1"))).toBe(false);
    expect(result.nodeMap.has(buildMessageId("cleared"))).toBe(true);
    expect(result.roots[0].message.id).toBe(buildMessageId("cleared"));
  });

  it("rejects a null updater id", () => {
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

    expect(() =>
      updateMessageInTree(tree, testMessageId("temp-1"), (msg) => ({
        ...msg,
        id: createInvalidPayload<Message["id"]>(null),
      })),
    ).toThrow("non-empty ID");
  });

  it("should update nested message", () => {
    const messages: Message[] = [
      createTestMessage({
        id: "1",
        role: "user",
        parts: [{ type: "text", text: "Hello" }],
        parent_chat_message_id: null,
        created_at: "2024-01-01T00:00:00Z",
      }),
      createTestMessage({
        id: "2",
        role: "assistant",
        parts: [{ type: "text", text: "Hi" }],
        parent_chat_message_id: "1",
        created_at: "2024-01-01T00:00:01Z",
      }),
    ];
    const tree = buildChatTreeFromMessages(messages);

    const result = updateMessageInTree(tree, testMessageId("2"), (msg) => ({
      ...msg,
      parts: [{ type: "text", text: "Updated child" }],
    }));

    const childNode = result.nodeMap.get(testMessageId("2"));
    expect(extractDisplayText(childNode!.message)).toBe("Updated child");
  });

  it("moves a message to the canonical parent when the updater changes parent", () => {
    const messages: Message[] = [
      createTestMessage({
        id: "root",
        role: "user",
        parts: [{ type: "text", text: "Root" }],
        parent_chat_message_id: null,
        created_at: "2024-01-01T00:00:00Z",
      }),
      createTestMessage({
        id: "old-parent",
        role: "assistant",
        parts: [{ type: "text", text: "Old parent" }],
        parent_chat_message_id: "root",
        created_at: "2024-01-01T00:00:01Z",
      }),
      createTestMessage({
        id: "new-parent",
        role: "assistant",
        parts: [{ type: "text", text: "New parent" }],
        parent_chat_message_id: "root",
        created_at: "2024-01-01T00:00:02Z",
      }),
      createTestMessage({
        id: "moved",
        role: "user",
        parts: [{ type: "text", text: "Moved" }],
        parent_chat_message_id: "old-parent",
        created_at: "2024-01-01T00:00:03Z",
      }),
    ];
    const tree = buildChatTreeFromMessages(messages);

    const result = updateMessageInTree(tree, testMessageId("moved"), (msg) => ({
      ...msg,
      parent_chat_message_id: testMessageId("new-parent"),
    }));

    expect(result.nodeMap.get(testMessageId("moved"))?.message.parent_chat_message_id).toBe(
      testMessageId("new-parent"),
    );
    expect(result.nodeMap.get(testMessageId("old-parent"))?.children.map((node) => node.message.id)).toEqual([]);
    expect(result.nodeMap.get(testMessageId("new-parent"))?.children.map((node) => node.message.id)).toEqual([
      testMessageId("moved"),
    ]);
    expect(getSiblingNodes(result, testMessageId("moved")).map((node) => node.message.id)).toEqual([
      testMessageId("moved"),
    ]);
  });

  it("cascades children when a canonical parent move also replaces the message id: stream-terminal-hint-not-canonical-graph", () => {
    const messages: Message[] = [
      createTestMessage({
        id: "root",
        role: "user",
        parts: [{ type: "text", text: "Root" }],
        parent_chat_message_id: null,
        created_at: "2024-01-01T00:00:00Z",
      }),
      createTestMessage({
        id: "old-parent",
        role: "assistant",
        parts: [{ type: "text", text: "Old parent" }],
        parent_chat_message_id: "root",
        created_at: "2024-01-01T00:00:01Z",
      }),
      createTestMessage({
        id: "new-parent",
        role: "assistant",
        parts: [{ type: "text", text: "New parent" }],
        parent_chat_message_id: "root",
        created_at: "2024-01-01T00:00:02Z",
      }),
      createTestMessage({
        id: "optimistic",
        role: "user",
        parts: [{ type: "text", text: "Optimistic" }],
        parent_chat_message_id: "old-parent",
        created_at: "2024-01-01T00:00:03Z",
      }),
      createTestMessage({
        id: "child",
        role: "assistant",
        parts: [{ type: "text", text: "Child" }],
        parent_chat_message_id: "optimistic",
        created_at: "2024-01-01T00:00:04Z",
      }),
    ];
    const tree = buildChatTreeFromMessages(messages);

    const result = updateMessageInTree(tree, testMessageId("optimistic"), (msg) => ({
      ...msg,
      id: testMessageId("canonical"),
      parent_chat_message_id: testMessageId("new-parent"),
    }));

    expect(result.nodeMap.has(testMessageId("optimistic"))).toBe(false);
    expect(result.nodeMap.get(testMessageId("canonical"))?.message.parent_chat_message_id).toBe(
      testMessageId("new-parent"),
    );
    expect(result.nodeMap.get(testMessageId("new-parent"))?.children.map((node) => node.message.id)).toEqual([
      testMessageId("canonical"),
    ]);
    expect(result.nodeMap.get(testMessageId("child"))?.message.parent_chat_message_id).toBe(testMessageId("canonical"));
    expect(result.nodeMap.get(testMessageId("canonical"))?.children.map((node) => node.message.id)).toEqual([
      testMessageId("child"),
    ]);
  });
});
