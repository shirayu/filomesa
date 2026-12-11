import { performance } from "node:perf_hooks";
import { describe, expect, it } from "vitest";
import { buildMessageId, buildSessionId, buildUserId } from "@/test/utils/semantic-type-builders";
import type { Message } from "@/types/chat";
import { buildChatTreeFromMessages, flattenChatTree, resolveActiveBranchMessages } from "../messages/tree";

const createMessages = (count: number): Message[] => {
  const baseTimestamp = Date.parse("2024-01-01T00:00:00Z");

  return Array.from({ length: count }, (_, index) => {
    const id = buildMessageId(`msg-${index}`);
    const parentIndex = index === 0 ? null : Math.floor((index - 1) / 2);
    const createdAt = new Date(baseTimestamp + index * 1000).toISOString();

    const message: Message = {
      id: id,
      role: index % 2 === 0 ? "user" : "assistant",
      parts: [{ type: "text", text: `Message ${index}` }],
      session_id: buildSessionId("session-1"),
      user_id: buildUserId("user-1"),
      parent_chat_message_id: parentIndex !== null ? buildMessageId(`msg-${parentIndex}`) : null,
      created_at: createdAt,
      isStreaming: false,
    };

    return message;
  });
};

describe("treeBuilder performance", () => {
  it("should build and traverse a 200-message tree within 100ms", () => {
    const messages = createMessages(200);

    const buildStart = performance.now();
    const tree = buildChatTreeFromMessages(messages);
    const buildDuration = performance.now() - buildStart;

    const branchStart = performance.now();
    const branch = resolveActiveBranchMessages(tree, messages[messages.length - 1]?.id ?? null);
    const branchDuration = performance.now() - branchStart;

    const flattenStart = performance.now();
    const flattened = flattenChatTree(tree);
    const flattenDuration = performance.now() - flattenStart;

    const totalDuration = buildDuration + branchDuration + flattenDuration;

    expect(tree.roots.length).toBeGreaterThan(0);
    expect(branch.length).toBeGreaterThan(0);
    expect(flattened).toHaveLength(messages.length);
    expect(totalDuration).toBeLessThan(100);
  });
});
