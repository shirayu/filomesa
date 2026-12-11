import { describe, expect, it } from "vitest";
import { testMessageId } from "@/features/chat/test-utils";
import { createInvalidPayload } from "@/test/utils/raw-boundary";
import type { Message } from "@/types/chat";
import { flattenChatTree } from "../../selectors";
import { createEmptyTree, createMultiBranchTree, createSimpleBranchTree } from "../fixtures";

describe("flattenChatTree", () => {
  it("should return empty array for empty tree", () => {
    const tree = createEmptyTree();
    const messages = flattenChatTree(tree);
    expect(messages).toEqual([]);
  });

  it("should flatten single branch tree", () => {
    const tree = createSimpleBranchTree();
    const messages = flattenChatTree(tree);
    expect(messages).toHaveLength(3);
    expect(messages.map((m) => m.id)).toEqual([testMessageId("1"), testMessageId("2"), testMessageId("3")]);
  });

  it("should flatten multi-branch tree", () => {
    const tree = createMultiBranchTree();
    const messages = flattenChatTree(tree);
    expect(messages).toHaveLength(4);
    const ids = messages.map((m) => m.id);
    expect(ids).toContain(testMessageId("1"));
    expect(ids).toContain(testMessageId("2a"));
    expect(ids).toContain(testMessageId("2b"));
    expect(ids).toContain(testMessageId("3a"));
  });

  it("should preserve message order by timestamp", () => {
    const tree = createSimpleBranchTree();
    const messages = flattenChatTree(tree);
    for (let i = 1; i < messages.length; i++) {
      const prevTime = messages[i - 1]?.created_at;
      const currTime = messages[i]?.created_at;
      if (prevTime && currTime) {
        expect(currTime >= prevTime).toBe(true);
      }
    }
  });

  it("should use cache if flatMessages is defined", () => {
    const cachedMessages = [createInvalidPayload<Message>({ id: "cached-1", text_content: "Cached" })];
    const tree = createSimpleBranchTree();
    tree.flatMessages = cachedMessages;
    const messages = flattenChatTree(tree);
    expect(messages).toBe(cachedMessages);
  });

  it("should traverse and flatten tree manually if flatMessages is undefined", () => {
    const tree = createSimpleBranchTree();
    // delete cached property to force traversal
    delete tree.flatMessages;
    const messages = flattenChatTree(tree);
    expect(messages).toHaveLength(3);
    expect(messages.map((m) => m.id)).toEqual([testMessageId("1"), testMessageId("2"), testMessageId("3")]);
  });
});
