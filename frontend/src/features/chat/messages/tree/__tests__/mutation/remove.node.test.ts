import { describe, expect, it } from "vitest";
import { createTestMessage, testMessageId } from "@/features/chat/test-utils";
import { buildMessageId } from "@/test/utils/semantic-type-builders";
import type { Message } from "@/types/chat";
import { buildChatTreeFromMessages } from "../../builders";
import { removeMessageAndSiblingsFromTree, removeMessageFromTree } from "../../mutation";

const createTreeMessage = (id: string, parent_chat_message_id: string | null): Message =>
  createTestMessage({
    id,
    role: parent_chat_message_id ? "assistant" : "user",
    text: id,
    parent_chat_message_id,
    created_at: "2024-01-01T00:00:00Z",
  });

describe("removeMessageFromTree", () => {
  it("should remove root message", () => {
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

    const result = removeMessageFromTree(tree, testMessageId("1"));

    expect(result.roots.length).toBe(0);
    expect(result.nodeMap.size).toBe(0);
  });

  it("should remove child message from parent", () => {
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

    const result = removeMessageFromTree(tree, testMessageId("2"));

    expect(result.roots.length).toBe(1);
    expect(result.roots[0].children.length).toBe(0);
    expect(result.nodeMap.size).toBe(1);
    expect(result.nodeMap.has(testMessageId("2"))).toBe(false);
  });

  it("should remove entire subtree", () => {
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
      createTestMessage({
        id: "3",
        role: "user",
        parts: [{ type: "text", text: "Thanks" }],
        parent_chat_message_id: "2",
        created_at: "2024-01-01T00:00:02Z",
      }),
    ];
    const tree = buildChatTreeFromMessages(messages);

    const result = removeMessageFromTree(tree, testMessageId("2"));

    expect(result.roots.length).toBe(1);
    expect(result.roots[0].children.length).toBe(0);
    expect(result.nodeMap.size).toBe(1);
    expect(result.nodeMap.has(testMessageId("2"))).toBe(false);
    expect(result.nodeMap.has(testMessageId("3"))).toBe(false);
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

    const result = removeMessageFromTree(tree, testMessageId("nonexistent"));

    expect(result).toBe(tree);
  });

  it("should remove branch from multi-root tree", () => {
    const messages: Message[] = [
      createTestMessage({
        id: "1",
        role: "user",
        parts: [{ type: "text", text: "First" }],
        parent_chat_message_id: null,
        created_at: "2024-01-01T00:00:00Z",
      }),
      createTestMessage({
        id: "2",
        role: "user",
        parts: [{ type: "text", text: "Second" }],
        parent_chat_message_id: null,
        created_at: "2024-01-01T00:00:01Z",
      }),
    ];
    const tree = buildChatTreeFromMessages(messages);

    const result = removeMessageFromTree(tree, testMessageId("1"));

    expect(result.roots.length).toBe(1);
    expect(result.roots[0].message.id).toBe(testMessageId("2"));
    expect(result.nodeMap.size).toBe(1);
  });

  it("should handle removing message with multiple children", () => {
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
        parts: [{ type: "text", text: "Hi A" }],
        parent_chat_message_id: "1",
        created_at: "2024-01-01T00:00:01Z",
      }),
      createTestMessage({
        id: "3",
        role: "assistant",
        parts: [{ type: "text", text: "Hi B" }],
        parent_chat_message_id: "1",
        created_at: "2024-01-01T00:00:02Z",
      }),
    ];
    const tree = buildChatTreeFromMessages(messages);

    const result = removeMessageFromTree(tree, testMessageId("1"));

    expect(result.roots.length).toBe(0);
    expect(result.nodeMap.size).toBe(0);
  });
});

describe("removeMessageAndSiblingsFromTree", () => {
  it("removes every root and descendant when a root message is targeted", () => {
    const tree = buildChatTreeFromMessages([
      createTreeMessage("root-a", null),
      createTreeMessage("child-a", "root-a"),
      createTreeMessage("root-b", null),
    ]);

    const result = removeMessageAndSiblingsFromTree(tree, testMessageId("root-a"));

    expect(result.roots).toEqual([]);
    expect(result.nodeMap.size).toBe(0);
  });

  it("removes all sibling descendants from nodeMap", () => {
    const tree = buildChatTreeFromMessages([
      createTreeMessage("root", null),
      createTreeMessage("sibling-a", "root"),
      createTreeMessage("child-a", "sibling-a"),
      createTreeMessage("sibling-b", "root"),
      createTreeMessage("child-b", "sibling-b"),
    ]);

    const result = removeMessageAndSiblingsFromTree(tree, testMessageId("sibling-a"));

    expect(result.roots).toHaveLength(1);
    expect(result.roots[0].children).toEqual([]);
    expect([...result.nodeMap.keys()].sort()).toEqual([testMessageId("root")]);
  });

  it("does not crash when the parent id is missing from nodeMap", () => {
    const tree = buildChatTreeFromMessages([createTreeMessage("root", null), createTreeMessage("child", "root")]);
    const childNode = tree.nodeMap.get(testMessageId("child"));
    if (childNode) {
      childNode.message = { ...childNode.message, parent_chat_message_id: buildMessageId("missing-parent") };
    }

    const result = removeMessageAndSiblingsFromTree(tree, testMessageId("child"));

    expect(result.nodeMap.has(testMessageId("child"))).toBe(true);
    expect(result.roots[0].children).toHaveLength(1);
  });
});
