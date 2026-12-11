import type { ChatTree, ChatTreeNode, Message } from "@/types/chat";
import type { MessageId } from "@/types/semantic-types.gen";
import { compareTimestamps, requireMessageId } from "../normalize";

type ParentLinkedMessage = {
  id: MessageId;
  parent_chat_message_id: MessageId | null;
};

/**
 * Selects the root-to-leaf path for an exported flat message graph.
 * The returned messages retain the source order and object identity.
 */
export const selectActivePathMessages = <MessageType extends ParentLinkedMessage>(
  messages: readonly MessageType[],
  activeLeafId: MessageId,
): MessageType[] => {
  if (!activeLeafId) {
    throw new Error("Active export path requires a message ID");
  }

  const messageById = new Map<MessageId, MessageType>();
  const childIds = new Set<MessageId>();
  for (const message of messages) {
    if (messageById.has(message.id)) {
      throw new Error(`Duplicate message ID in export: ${message.id}`);
    }
    messageById.set(message.id, message);
    if (message.parent_chat_message_id !== null) {
      childIds.add(message.parent_chat_message_id);
    }
  }

  const activeMessage = messageById.get(activeLeafId);
  if (!activeMessage) {
    throw new Error("Active export path message was not found");
  }
  if (childIds.has(activeLeafId)) {
    throw new Error("Active export path message is not a leaf");
  }

  const pathIds: MessageId[] = [];
  const visitedIds = new Set<MessageId>();
  let current: MessageType | undefined = activeMessage;
  while (current) {
    if (visitedIds.has(current.id)) {
      throw new Error("Cyclic parent chain in export");
    }
    visitedIds.add(current.id);
    pathIds.push(current.id);

    const parentId = current.parent_chat_message_id;
    if (parentId === null) {
      break;
    }
    current = messageById.get(parentId);
    if (!current) {
      throw new Error("Broken parent chain in export");
    }
  }

  const pathIdSet = new Set(pathIds);
  return messages.filter((message) => pathIdSet.has(message.id));
};

const collectNodesToRoot = (tree: ChatTree, targetNode: ChatTreeNode): ChatTreeNode[] => {
  const nodes: ChatTreeNode[] = [];
  let current: ChatTreeNode | undefined = targetNode;

  while (current) {
    nodes.push(current);
    const parentChatMessageId = current.message.parent_chat_message_id;
    if (!parentChatMessageId) {
      break;
    }
    current = tree.nodeMap.get(parentChatMessageId);
  }

  return nodes.reverse();
};

/**
 * Collects all messages from root to the given ancestor id (inclusive).
 * This id must be an actual node's own id (e.g. a message's parent id) — there is no
 * "unspecified" fallback. A `null` ancestorId (no parent) always yields an empty array.
 * Use this when walking up from a specific message, e.g. building request history for a
 * new sibling message. Do not pass an "active leaf" id here; use `resolveActiveBranchMessages`
 * for that instead.
 * @returns Array of messages ordered from root to ancestorId
 */
export const collectAncestorMessages = (tree: ChatTree, ancestorId: MessageId | null): Message[] => {
  if (ancestorId === null) {
    return [];
  }
  const targetNode = tree.nodeMap.get(ancestorId);
  if (!targetNode) {
    return [];
  }
  return collectNodesToRoot(tree, targetNode).map((node) => node.message);
};

/**
 * Resolves the currently displayed branch and collects all messages from root to leaf.
 * If preferredLeafId is null/unresolved, falls back to the tree's globally latest leaf node —
 * this fallback is only correct for "which branch is currently active/displayed" resolution
 * (e.g. UI selection state). Do not pass a message's parent id here; use
 * `collectAncestorMessages` for that instead.
 * @returns Array of messages ordered from root to leaf
 */
export const resolveActiveBranchMessages = (tree: ChatTree, preferredLeafId: MessageId | null): Message[] => {
  if (tree.roots.length === 0) {
    return [];
  }

  const targetNode = preferredLeafId === null ? findLatestLeafNode(tree) : tree.nodeMap.get(preferredLeafId);
  if (!targetNode) {
    return [];
  }

  return collectNodesToRoot(tree, targetNode).map((node) => node.message);
};

/**
 * Resolves the currently displayed branch and collects all nodes from root to leaf.
 * Same active-leaf resolution semantics as `resolveActiveBranchMessages` (null falls back to
 * the tree's globally latest leaf). Do not pass a message's parent id here.
 * @returns Array of nodes ordered from root to leaf
 */
export const resolveActiveBranchNodes = (tree: ChatTree, preferredLeafId: MessageId | null): ChatTreeNode[] => {
  if (tree.roots.length === 0) {
    return [];
  }

  const targetNode = (preferredLeafId ? tree.nodeMap.get(preferredLeafId) : undefined) ?? findLatestLeafNode(tree);
  if (!targetNode) {
    return [];
  }

  return collectNodesToRoot(tree, targetNode);
};

/**
 * Collects the descendants of a message on the currently active branch.
 * Sibling branches are intentionally excluded from the result.
 */
export const collectActiveDescendantNodes = (
  tree: ChatTree,
  sourceMessageId: MessageId,
  activeLeafId: MessageId | null,
): ChatTreeNode[] => {
  const branchNodes = resolveActiveBranchNodes(tree, activeLeafId);
  const sourceIndex = branchNodes.findIndex((node) => node.message.id === sourceMessageId);
  return sourceIndex < 0 ? [] : branchNodes.slice(sourceIndex + 1);
};

/**
 * Flattens the entire chat tree into a single array of messages
 * Uses depth-first traversal
 */
export const flattenChatTree = (tree: ChatTree): Message[] => {
  if (tree.flatMessages) {
    return tree.flatMessages;
  }
  if (tree.roots.length === 0) {
    return [];
  }

  const result: Message[] = [];
  const stack: ChatTreeNode[] = [...tree.roots].reverse();

  while (stack.length > 0) {
    const node = stack.pop()!;
    result.push(node.message);
    for (let index = node.children.length - 1; index >= 0; index -= 1) {
      stack.push(node.children[index]);
    }
  }

  return result;
};

/**
 * Finds the latest leaf node in the tree based on timestamps
 * A leaf node is a node with no children
 * @returns The latest leaf node or null if tree is empty
 */
export const findLatestLeafNode = (tree: ChatTree): ChatTreeNode | null => {
  if (tree.roots.length === 0) {
    return null;
  }

  let latest: ChatTreeNode | null = null;
  const stack: ChatTreeNode[] = [...tree.roots];

  while (stack.length > 0) {
    const node = stack.pop()!;
    if (node.children.length === 0) {
      if (!latest || compareTimestamps(node.message, latest.message) > 0) {
        latest = node;
      }
    }
    for (const child of node.children) {
      stack.push(child);
    }
  }

  return latest ?? tree.roots[tree.roots.length - 1] ?? null;
};

/**
 * Finds the ID of the latest leaf node in the tree
 */
export const findLatestLeafId = (tree: ChatTree): MessageId | null => {
  if (tree.latestLeafId !== undefined) {
    return tree.latestLeafId;
  }
  const latestNode = findLatestLeafNode(tree);
  return latestNode?.message.id ?? null;
};

/**
 * Finds the latest leaf node within a subtree rooted at the given node
 */
export const findLatestLeafNodeInSubtree = (root: ChatTreeNode): ChatTreeNode => {
  let latest: ChatTreeNode = root;
  const stack: ChatTreeNode[] = [root];

  while (stack.length > 0) {
    const node = stack.pop()!;
    if (node.children.length === 0) {
      if (compareTimestamps(node.message, latest.message) >= 0) {
        latest = node;
      }
    }
    for (const child of node.children) {
      stack.push(child);
    }
  }

  return latest;
};

/**
 * Finds the ID of the latest leaf node under the specified node
 */
export const findLatestLeafIdUnderNode = (node: ChatTreeNode): MessageId =>
  requireMessageId(findLatestLeafNodeInSubtree(node).message);

/**
 * Walks from the active leaf up through parent_chat_message_id and returns the id of the
 * nearest ancestor (inclusive of the leaf itself) that carries edited_source_message_id or
 * continuation_source_message_id metadata. Returns null when the active branch has neither
 * (a plain, unedited conversation).
 *
 * Example: given `m1 -> a1 -> m2 -> a2` with a sibling branch `m1 -> a1 -> edited-m2 ->
 * edited-a2` created by editing `m2` (edited-m2.edited_source_message_id === m2.id), calling
 * this with the `a2` leaf returns null, and with the `edited-a2` leaf returns `edited-m2`
 * (the entry point of the edited branch, not the shared root `m1`). Appending further
 * messages after `edited-a2` keeps returning `edited-m2` since none of the appended messages
 * carry edited/continuation metadata.
 *
 * Walking leaf-to-root (rather than root-to-leaf) matters: re-editing a branch inserts a newer
 * sibling closer to the leaf, and the leaf-to-root walk finds that newer entry first, keeping
 * identity in sync with which branch is actually being displayed.
 */
export const getActiveBranchEntryId = (tree: ChatTree, activeMessageId: MessageId | null): MessageId | null => {
  let currentId = activeMessageId;

  while (currentId !== null) {
    const node = tree.nodeMap.get(currentId);
    if (!node) {
      return null;
    }

    const { message } = node;
    if (message.edited_source_message_id != null || message.continuation_source_message_id != null) {
      return message.id;
    }

    currentId = message.parent_chat_message_id;
  }

  return null;
};
