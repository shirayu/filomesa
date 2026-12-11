import { describe, expect, it } from "vitest";
import { createTestMessage, testMessageId } from "@/features/chat/test-utils";
import { createInvalidPayload } from "@/test/utils/raw-boundary";
import type { ChatTree, Message } from "@/types/chat";
import { buildChatTreeFromMessages } from "../../builders";
import { insertMessageIntoTree } from "../../mutation";
import { assertTreeStructureIntegrity } from "../fixtures";

describe("insertMessageIntoTree", () => {
  it("should insert root message when parent is null", () => {
    const tree: ChatTree = { roots: [], nodeMap: new Map() };
    const message: Message = createTestMessage({
      id: "1",
      role: "user",
      parts: [{ type: "text", text: "Hello" }],
      parent_chat_message_id: null,
      created_at: "2024-01-01T00:00:00Z",
    });

    const result = insertMessageIntoTree(tree, message);

    expect(result.roots.length).toBe(1);
    expect(result.roots[0].message.id).toBe(testMessageId("1"));
    expect(result.nodeMap.size).toBe(1);
    assertTreeStructureIntegrity(result);
  });

  it("should insert child message under existing parent", () => {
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
    const childMessage: Message = createTestMessage({
      id: "2",
      role: "assistant",
      parts: [{ type: "text", text: "Hi" }],
      parent_chat_message_id: "1",
      created_at: "2024-01-01T00:00:01Z",
    });

    const result = insertMessageIntoTree(tree, childMessage);

    expect(result.roots.length).toBe(1);
    expect(result.roots[0].children.length).toBe(1);
    expect(result.roots[0].children[0].message.id).toBe(testMessageId("2"));
    expect(result.nodeMap.size).toBe(2);
    assertTreeStructureIntegrity(result);
  });

  it("should add as root if parent not found", () => {
    const tree: ChatTree = { roots: [], nodeMap: new Map() };
    const message: Message = createTestMessage({
      id: "2",
      role: "assistant",
      parts: [{ type: "text", text: "Hi" }],
      parent_chat_message_id: "nonexistent",
      created_at: "2024-01-01T00:00:01Z",
    });

    const result = insertMessageIntoTree(tree, message);

    expect(result.roots.length).toBe(1);
    expect(result.roots[0].message.id).toBe(testMessageId("2"));
  });

  it("should normalize message before inserting", () => {
    const tree: ChatTree = { roots: [], nodeMap: new Map() };
    const message: Message = createTestMessage({
      id: "1",
      role: "user",
      parts: [{ type: "text", text: "Hello" }],
      parent_chat_message_id: null,
      created_at: "2024-01-01T00:00:00Z",
    });

    const result = insertMessageIntoTree(tree, message);

    expect(result.roots[0].message.isStreaming).toBe(false);
  });

  it("should reject inserting a duplicate message ID", () => {
    const tree = buildChatTreeFromMessages([createTestMessage({ id: "1", role: "user" })]);
    const duplicate = createTestMessage({ id: "1", role: "assistant" });

    expect(() => insertMessageIntoTree(tree, duplicate)).toThrow("Duplicate chat tree message ID");
  });

  it("should reject inserting a message without an ID", () => {
    const tree = buildChatTreeFromMessages([]);
    const message = createInvalidPayload<Message>({
      ...createTestMessage({ id: "missing-id", role: "user" }),
      id: null,
    });

    expect(() => insertMessageIntoTree(tree, message)).toThrow("non-empty ID");
  });
});
