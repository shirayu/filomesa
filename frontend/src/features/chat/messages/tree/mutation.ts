import type { ChatTree, ChatTreeNode, Message } from "@/types/chat";
import type { MessageId } from "@/types/semantic-types.gen";
import { normalizeMessage, registerTreeNode, requireMessageId } from "./normalize";

/**
 * Clone a single node with all its children recursively
 */
const cloneNode = (node: ChatTreeNode, nodeMap: Map<MessageId, ChatTreeNode>): ChatTreeNode => {
  const clonedMessage = normalizeMessage(node.message);
  const clonedChildren = node.children.map((child) => cloneNode(child, nodeMap));
  const clonedNode: ChatTreeNode = {
    message: clonedMessage,
    children: clonedChildren,
  };
  registerTreeNode(nodeMap, clonedNode);
  return clonedNode;
};

/**
 * Deep clone an entire ChatTree
 */
export const cloneChatTree = (tree: ChatTree): ChatTree => {
  const nodeMap = new Map<MessageId, ChatTreeNode>();
  const clonedRoots = tree.roots.map((node) => cloneNode(node, nodeMap));
  return {
    roots: clonedRoots,
    nodeMap,
    flatMessages: undefined,
    latestLeafId: undefined,
  };
};

/**
 * Collect all message IDs in a subtree (including the root)
 */
const collectSubtreeIds = (node: ChatTreeNode): MessageId[] => {
  const ids: MessageId[] = [];
  const stack: ChatTreeNode[] = [node];
  while (stack.length > 0) {
    const current = stack.pop()!;
    ids.push(requireMessageId(current.message));
    for (const child of current.children) {
      stack.push(child);
    }
  }
  return ids;
};

/**
 * Insert a message into the tree at the appropriate location
 * If the parent exists, adds the message as a child
 * If no parent exists or parent not found, adds as a root
 */
export const insertMessageIntoTree = (tree: ChatTree, message: Message): ChatTree => {
  const normalized = normalizeMessage(message);
  const cloned = cloneChatTree(tree);
  const newNode: ChatTreeNode = {
    message: normalized,
    children: [],
  };

  registerTreeNode(cloned.nodeMap, newNode);

  const parentChatMessageId = normalized.parent_chat_message_id;
  if (!parentChatMessageId) {
    cloned.roots = [...cloned.roots, newNode];
    return cloned;
  }

  const parentNode = cloned.nodeMap.get(parentChatMessageId);
  if (!parentNode) {
    cloned.roots = [...cloned.roots, newNode];
    return cloned;
  }

  parentNode.children = [...parentNode.children, newNode];
  return cloned;
};

/**
 * Update a message in the tree using an updater function
 * Returns the original tree if the message is not found
 */
export const updateMessageInTree = (
  tree: ChatTree,
  messageId: MessageId,
  updater: (message: Message) => Message,
): ChatTree => {
  if (!tree.nodeMap.has(messageId)) {
    return tree;
  }

  const cloned = cloneChatTree(tree);
  const targetNode = cloned.nodeMap.get(messageId);
  if (!targetNode) {
    return tree;
  }

  const updated = normalizeMessage(updater(targetNode.message));
  const updatedId = requireMessageId(updated);
  if (updated.parent_chat_message_id !== targetNode.message.parent_chat_message_id) {
    const messages = tree.flatMessages ?? collectMessagesFromTree(cloned.roots);
    return rebuildTreeWithReplacedMessage(messages, messageId, updated);
  }
  targetNode.message = updated;

  if (updated.id !== messageId) {
    cloned.nodeMap.delete(messageId);
    if (cloned.nodeMap.has(updatedId)) {
      throw new Error(`Duplicate chat tree message ID: ${updatedId}`);
    }
    cloned.nodeMap.set(updatedId, targetNode);
  }

  return cloned;
};

const collectMessagesFromTree = (roots: ChatTreeNode[]): Message[] => {
  const messages: Message[] = [];
  const stack = [...roots].reverse();

  while (stack.length > 0) {
    const node = stack.pop()!;
    messages.push(node.message);
    for (let index = node.children.length - 1; index >= 0; index -= 1) {
      stack.push(node.children[index]);
    }
  }

  return messages;
};

const rebuildTreeWithReplacedMessage = (messages: Message[], replacedId: MessageId, replacement: Message): ChatTree => {
  const replacementId = requireMessageId(replacement);
  const nodeMap = new Map<MessageId, ChatTreeNode>();
  const nodes = messages.map((message) => {
    let nextMessage = message.id === replacedId ? replacement : message;
    if (replacementId !== replacedId && message.parent_chat_message_id === replacedId) {
      // lint: domain-spread-allow - same-context tree rebuild cascades canonical id replacement to children
      nextMessage = { ...message, parent_chat_message_id: replacementId };
    }
    const normalized = normalizeMessage(nextMessage);
    const node: ChatTreeNode = { message: normalized, children: [] };
    registerTreeNode(nodeMap, node);
    return node;
  });
  const roots: ChatTreeNode[] = [];

  for (const node of nodes) {
    const parentChatMessageId = node.message.parent_chat_message_id;
    if (!parentChatMessageId) {
      roots.push(node);
      continue;
    }
    const parentNode = nodeMap.get(parentChatMessageId);
    if (!parentNode) {
      roots.push(node);
      continue;
    }
    parentNode.children.push(node);
  }

  return {
    roots,
    nodeMap,
    flatMessages: undefined,
    latestLeafId: undefined,
  };
};

/**
 * Update a message ID in the tree and cascade the change to all children
 * Updates parent_chat_message_id in all direct children
 */
export const updateMessageIdInTree = (tree: ChatTree, oldId: MessageId, newId: MessageId): ChatTree => {
  if (oldId === newId || !tree.nodeMap.has(oldId)) {
    return tree;
  }

  const cloned = cloneChatTree(tree);
  if (!newId || cloned.nodeMap.has(newId)) {
    throw new Error(`Duplicate or empty chat tree message ID: ${newId}`);
  }
  const targetNode = cloned.nodeMap.get(oldId);
  if (!targetNode) {
    return tree;
  }

  cloned.nodeMap.delete(oldId);

  // lint: domain-spread-allow - same-context tree id replacement after persistence
  targetNode.message = normalizeMessage({
    ...targetNode.message,
    id: newId,
  });

  cloned.nodeMap.set(newId, targetNode);

  const queue = [...targetNode.children];
  while (queue.length > 0) {
    const child = queue.shift()!;
    if (child.message.parent_chat_message_id === oldId) {
      // lint: domain-spread-allow - same-context parent id replacement after persistence
      child.message = normalizeMessage({
        ...child.message,
        parent_chat_message_id: newId,
      });
    }
    queue.push(...child.children);
  }

  return cloned;
};

/**
 * Remove a message, all its siblings, and all their descendants from the tree.
 * The parent message is kept; only the children of the parent are removed.
 */
export const removeMessageAndSiblingsFromTree = (tree: ChatTree, messageId: MessageId): ChatTree => {
  if (!tree.nodeMap.has(messageId)) {
    return tree;
  }

  const cloned = cloneChatTree(tree);
  const targetNode = cloned.nodeMap.get(messageId);
  if (!targetNode) {
    return tree;
  }

  const parentChatMessageId = targetNode.message.parent_chat_message_id;

  if (!parentChatMessageId) {
    // All roots are siblings — remove everything
    for (const root of cloned.roots) {
      for (const id of collectSubtreeIds(root)) {
        cloned.nodeMap.delete(id);
      }
    }
    cloned.roots = [];
    return cloned;
  }

  const parentNode = cloned.nodeMap.get(parentChatMessageId);
  if (!parentNode) {
    return cloned;
  }

  for (const sibling of parentNode.children) {
    for (const id of collectSubtreeIds(sibling)) {
      cloned.nodeMap.delete(id);
    }
  }
  parentNode.children = [];
  return cloned;
};

/**
 * Remove a message and all its descendants from the tree
 * Removes from nodeMap and parent's children array
 */
export const removeMessageFromTree = (tree: ChatTree, messageId: MessageId): ChatTree => {
  if (!tree.nodeMap.has(messageId)) {
    return tree;
  }

  const cloned = cloneChatTree(tree);
  const targetNode = cloned.nodeMap.get(messageId);
  if (!targetNode) {
    return tree;
  }

  const parentChatMessageId = targetNode.message.parent_chat_message_id;

  const idsToRemove = collectSubtreeIds(targetNode);
  for (const id of idsToRemove) {
    cloned.nodeMap.delete(id);
  }

  if (!parentChatMessageId) {
    cloned.roots = cloned.roots.filter((root) => root !== targetNode);
    return cloned;
  }

  const parentNode = cloned.nodeMap.get(parentChatMessageId);
  if (parentNode) {
    parentNode.children = parentNode.children.filter((child) => child !== targetNode);
  }

  return cloned;
};
