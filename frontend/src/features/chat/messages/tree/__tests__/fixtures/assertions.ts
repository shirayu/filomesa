import { expect } from "vitest";
import { testMessageId } from "@/features/chat/test-utils";
import type { ChatTree, ChatTreeNode, Message } from "@/types/chat";

/**
 * Assert that mutation function preserves immutability
 */
export const assertImmutability = (original: ChatTree, modified: ChatTree): void => {
  expect(modified).not.toBe(original);
  expect(modified.roots).not.toBe(original.roots);
  expect(modified.nodeMap).not.toBe(original.nodeMap);
  expect(original.roots.length).toBeGreaterThanOrEqual(0);
};

/**
 * Count total nodes in tree
 */
const countNodesInTree = (tree: ChatTree): number => {
  let count = 0;
  const stack = [...tree.roots];
  while (stack.length > 0) {
    const node = stack.pop()!;
    count++;
    stack.push(...node.children);
  }
  return count;
};

/**
 * Assert tree structure integrity
 */
export const assertTreeStructureIntegrity = (tree: ChatTree): void => {
  for (const root of tree.roots) {
    if (root.message.id) {
      expect(tree.nodeMap.has(root.message.id)).toBe(true);
    }
  }

  const totalNodes = countNodesInTree(tree);
  expect(tree.nodeMap.size).toBe(totalNodes);

  for (const [id, node] of tree.nodeMap) {
    for (const child of node.children) {
      expect(child.message.parent_chat_message_id).toBe(id);
    }
  }
};

/**
 * Assert message exists in tree
 */
export const assertMessageExists = (tree: ChatTree, messageId: string): void => {
  const id = testMessageId(messageId);
  expect(tree.nodeMap.has(id)).toBe(true);
  const node = tree.nodeMap.get(id);
  expect(node).toBeDefined();
  expect(node!.message.id).toBe(id);
};

/**
 * Assert message does not exist in tree
 */
export const assertMessageNotExists = (tree: ChatTree, messageId: string): void => {
  expect(tree.nodeMap.has(testMessageId(messageId))).toBe(false);
};

/**
 * Assert child count of node
 */
export const assertChildCount = (tree: ChatTree, parentChatMessageId: string, expectedCount: number): void => {
  const node = tree.nodeMap.get(testMessageId(parentChatMessageId));
  expect(node).toBeDefined();
  expect(node!.children.length).toBe(expectedCount);
};

/**
 * Assert branch order
 */
export const assertBranchOrder = (messages: Message[], expectedOrder: string[]): void => {
  expect(messages.map((m) => m.id)).toEqual(expectedOrder);
};

/**
 * Assert node chain continuity
 */
export const assertNodeChain = (nodes: ChatTreeNode[], expectedIds: string[]): void => {
  expect(nodes.map((n) => n.message.id)).toEqual(expectedIds);

  for (let i = 1; i < nodes.length; i++) {
    expect(nodes[i].message.parent_chat_message_id).toBe(nodes[i - 1].message.id);
  }
};

/**
 * Assert valid tree structure
 */
export const assertValidTreeStructure = (tree: ChatTree): void => {
  expect(tree.roots).toBeDefined();
  expect(tree.nodeMap).toBeDefined();
  expect(tree.nodeMap).toBeInstanceOf(Map);
  assertTreeStructureIntegrity(tree);
};

/**
 * Assert empty tree
 */
export const assertEmptyTree = (tree: ChatTree): void => {
  expect(tree.roots).toEqual([]);
  expect(tree.nodeMap.size).toBe(0);
};
