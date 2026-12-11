import type { ChatMessageResponse } from "@/types/api/types.gen";
import type { ChatTree, ChatTreeNode, Message } from "@/types/chat";
import type { MessageId } from "@/types/semantic-types.gen";
import { compareTimestamps, messageFromResponse, normalizeMessage, registerTreeNode } from "./normalize";

/**
 * Creates an empty chat tree with no messages
 */
export const createEmptyChatTree = (): ChatTree => ({
  roots: [],
  nodeMap: new Map<MessageId, ChatTreeNode>(),
  flatMessages: [],
  latestLeafId: null,
});

const finalizeBuiltTree = (
  roots: ChatTreeNode[],
  nodeMap: Map<MessageId, ChatTreeNode>,
  flatMessages: Message[],
): ChatTree => {
  let latestLeaf: ChatTreeNode | null = null;

  for (const node of nodeMap.values()) {
    if (node.children.length > 0) {
      continue;
    }
    if (!latestLeaf || compareTimestamps(node.message, latestLeaf.message) > 0) {
      latestLeaf = node;
    }
  }

  return {
    roots,
    nodeMap,
    flatMessages,
    latestLeafId: latestLeaf?.message.id ?? null,
  };
};

/**
 * Builds a chat tree from a flat array of messages
 * Messages are connected by parent_chat_message_id references
 */
export const buildChatTreeFromMessages = (messages: Message[]): ChatTree => {
  if (!messages || messages.length === 0) {
    return createEmptyChatTree();
  }

  const nodeMap = new Map<MessageId, ChatTreeNode>();
  const nodes = messages.map((message) => {
    const normalized = normalizeMessage(message);
    const node: ChatTreeNode = {
      message: normalized,
      children: [],
    };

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

  return finalizeBuiltTree(
    roots,
    nodeMap,
    nodes.map((node) => node.message),
  );
};

/**
 * Builds a chat tree from API flat message array
 * Converts flat ChatMessageResponse[] to tree structure
 */
export const buildChatTreeFromApiMessages = (messages: ChatMessageResponse[]): ChatTree => {
  if (!messages || messages.length === 0) {
    return createEmptyChatTree();
  }

  const nodeMap = new Map<MessageId, ChatTreeNode>();
  const nodes = messages.map((apiMessage) => {
    const message = messageFromResponse(apiMessage);
    const node: ChatTreeNode = {
      message,
      children: [],
    };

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

  return finalizeBuiltTree(
    roots,
    nodeMap,
    nodes.map((node) => node.message),
  );
};
