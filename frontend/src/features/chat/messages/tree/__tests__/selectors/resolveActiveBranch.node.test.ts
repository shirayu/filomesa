import { describe, expect, it } from "vitest";
import { testMessageId } from "@/features/chat/test-utils";
import { createInvalidPayload } from "@/test/utils/raw-boundary";
import type { ChatTree, ChatTreeNode } from "@/types/chat";
import { resolveActiveBranchMessages, resolveActiveBranchNodes } from "../../selectors";
import { assertBranchOrder, assertNodeChain, createMultiBranchTree, createSimpleBranchTree } from "../fixtures";

const createMalformedNode = (children: unknown): ChatTreeNode => {
  const node: ChatTreeNode = Object.create(null);
  Reflect.set(node, "message", { id: "root", parent_chat_message_id: null, created_at: "2026-07-02T12:00:00Z" });
  Reflect.set(node, "children", children);
  return node;
};

describe("resolveActiveBranchMessages", () => {
  it("should return empty array for empty tree", () => {
    const tree: ChatTree = { roots: [], nodeMap: new Map() };
    const messages = resolveActiveBranchMessages(tree, null);
    expect(messages).toEqual([]);
  });

  it("should collect branch to specified leaf", () => {
    const tree = createSimpleBranchTree();
    const messages = resolveActiveBranchMessages(tree, testMessageId("3"));
    assertBranchOrder(messages, [testMessageId("1"), testMessageId("2"), testMessageId("3")]);
  });

  it("should use latest leaf when leafId is null", () => {
    const tree = createMultiBranchTree();
    const messages = resolveActiveBranchMessages(tree, null);
    expect(messages.length).toBeGreaterThan(0);
    expect(messages[0].id).toBe(testMessageId("1"));
  });

  it("should return empty for invalid leafId", () => {
    const tree = createSimpleBranchTree();
    const messages = resolveActiveBranchMessages(tree, testMessageId("invalid-id"));
    expect(messages).toEqual([]);
  });

  it("should handle multi-branch tree", () => {
    const tree = createMultiBranchTree();
    const messages = resolveActiveBranchMessages(tree, testMessageId("3a"));
    assertBranchOrder(messages, [testMessageId("1"), testMessageId("2a"), testMessageId("3a")]);
  });

  it("should return empty array if targetNode is undefined (leafId is null but no latest leaf can be found)", () => {
    let callCount = 0;
    const rootNode = createMalformedNode(
      Object.create(Array.prototype, {
        length: { value: 1 },
        [Symbol.iterator]: {
          value: function* () {
            // yield nothing
          },
        },
      }),
    );
    const tree: ChatTree = {
      get roots() {
        callCount++;
        if (callCount >= 4) {
          return createInvalidPayload<ChatTreeNode[]>([null]);
        }
        return [rootNode];
      },
      nodeMap: new Map(),
    };
    const messages = resolveActiveBranchMessages(tree, null);
    expect(messages).toEqual([]);
  });
});

describe("resolveActiveBranchNodes", () => {
  it("should return empty array for empty tree", () => {
    const tree: ChatTree = { roots: [], nodeMap: new Map() };
    const nodes = resolveActiveBranchNodes(tree, null);
    expect(nodes).toEqual([]);
  });

  it("should collect nodes to specified leaf", () => {
    const tree = createSimpleBranchTree();
    const nodes = resolveActiveBranchNodes(tree, testMessageId("3"));
    assertNodeChain(nodes, [testMessageId("1"), testMessageId("2"), testMessageId("3")]);
  });

  it("should use latest leaf when leafId is null", () => {
    const tree = createMultiBranchTree();
    const nodes = resolveActiveBranchNodes(tree, null);
    expect(nodes.length).toBeGreaterThan(0);
    expect(nodes[0].message.id).toBe(testMessageId("1"));
  });

  it("should fallback to latest leaf when leafId is invalid", () => {
    const tree = createSimpleBranchTree();
    const nodes = resolveActiveBranchNodes(tree, testMessageId("invalid-id"));
    assertNodeChain(nodes, [testMessageId("1"), testMessageId("2"), testMessageId("3")]);
  });

  it("should maintain parent-child relationships", () => {
    const tree = createMultiBranchTree();
    const nodes = resolveActiveBranchNodes(tree, testMessageId("3a"));
    expect(nodes).toHaveLength(3);
    expect(nodes[1].message.parent_chat_message_id).toBe(nodes[0].message.id);
    expect(nodes[2].message.parent_chat_message_id).toBe(nodes[1].message.id);
  });

  it("should return empty array if targetNode is undefined (no latest leaf can be found)", () => {
    let callCount = 0;
    const rootNode = createMalformedNode(
      Object.create(Array.prototype, {
        length: { value: 1 },
        [Symbol.iterator]: {
          value: function* () {
            // yield nothing
          },
        },
      }),
    );
    const tree: ChatTree = {
      get roots() {
        callCount++;
        // callCount inside resolveActiveBranchNodes:
        // L56: roots.length
        // L67: findLatestLeafNode (L125: roots.length, L130: [...tree.roots], L144: tree.roots[...])
        if (callCount >= 4) {
          return createInvalidPayload<ChatTreeNode[]>([null]);
        }
        return [rootNode];
      },
      nodeMap: new Map(),
    };
    const nodes = resolveActiveBranchNodes(tree, testMessageId("invalid-id"));
    expect(nodes).toEqual([]);
  });
});
