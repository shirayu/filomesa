import { describe, expect, it } from "vitest";
import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import { createTestMessage, testMessageId } from "@/features/chat/test-utils";
import type { Message } from "@/types/chat";
import { buildChatTreeFromMessages } from "../../builders";
import { cloneChatTree } from "../../mutation";
import { assertImmutability } from "../fixtures";

describe("cloneChatTree", () => {
  it("should create a deep copy of the tree", () => {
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
    const cloned = cloneChatTree(tree);

    assertImmutability(tree, cloned);
    expect(cloned.roots.length).toBe(tree.roots.length);
    expect(cloned.nodeMap.size).toBe(tree.nodeMap.size);
  });

  it("should preserve message data in cloned tree", () => {
    const messages: Message[] = [
      createTestMessage({
        id: "1",
        role: "user",
        parts: [{ type: "text", text: "Test" }],
        parent_chat_message_id: null,
        created_at: "2024-01-01T00:00:00Z",
        generation_request: { model: "gpt-4" },
      }),
    ];
    const tree = buildChatTreeFromMessages(messages);
    const cloned = cloneChatTree(tree);

    const original = tree.nodeMap.get(testMessageId("1"));
    const clonedNode = cloned.nodeMap.get(testMessageId("1"));

    expect(clonedNode).toBeDefined();
    expect(clonedNode?.message).not.toBe(original?.message);
    expect(extractDisplayText(clonedNode!.message)).toBe("Test");
    expect(clonedNode?.message.generation_request).toEqual({ model: "gpt-4" });
  });
});
