import type { ChatTree, ChatTreeNode } from "@/types/chat";
import type { MessageId } from "@/types/semantic-types.gen";

/**
 * Finds a node by its message ID
 * @param tree - Chat tree to search in
 * @param targetId - Message ID to find
 * @returns The node if found, null otherwise
 */
export const findNodeById = (tree: ChatTree, targetId: MessageId): ChatTreeNode | null => {
  return tree.nodeMap.get(targetId) ?? null;
};

/**
 * Finds the parent node of a given node
 * @param tree - Chat tree to search in
 * @param nodeId - ID of the node whose parent to find
 * @returns The parent node if found, null otherwise
 */
export const findParentNode = (tree: ChatTree, nodeId: MessageId): ChatTreeNode | null => {
  const node = tree.nodeMap.get(nodeId);
  if (!node) {
    return null;
  }

  const parentChatMessageId = node.message.parent_chat_message_id;
  if (!parentChatMessageId) {
    return null;
  }

  return tree.nodeMap.get(parentChatMessageId) ?? null;
};

/**
 * Gets all sibling nodes of the specified node
 * If nodeId is null, returns root nodes
 * @returns Array of sibling nodes (nodes with the same parent)
 */
export const getSiblingNodes = (tree: ChatTree, nodeId: MessageId | null): ChatTreeNode[] => {
  if (!nodeId) {
    return tree.roots;
  }

  const target = tree.nodeMap.get(nodeId);
  if (!target) {
    return tree.roots;
  }

  const parentChatMessageId = target.message.parent_chat_message_id;
  if (!parentChatMessageId) {
    return tree.roots;
  }

  const parentNode = tree.nodeMap.get(parentChatMessageId);
  if (!parentNode) {
    return tree.roots;
  }

  return parentNode.children;
};
