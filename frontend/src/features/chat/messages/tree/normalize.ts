import type { ChatMessageResponse } from "@/types/api/types.gen";
import type { ChatTreeNode, Message } from "@/types/chat";
import type { MessageId } from "@/types/semantic-types.gen";

export const requireMessageId = (message: Message): MessageId => {
  if (!message.id) {
    throw new Error("Chat tree messages must include a non-empty ID");
  }
  return message.id;
};

/**
 * Registers a node under its message ID in a ChatTree nodeMap, rejecting duplicates
 * instead of silently overwriting an existing node (which would desync roots/children
 * from nodeMap identity).
 */
export const registerTreeNode = (nodeMap: Map<MessageId, ChatTreeNode>, node: ChatTreeNode): MessageId => {
  const messageId = requireMessageId(node.message);
  if (nodeMap.has(messageId)) {
    throw new Error(`Duplicate chat tree message ID: ${messageId}`);
  }
  nodeMap.set(messageId, node);
  return messageId;
};

/**
 * Normalizes a message by ensuring all required fields have default values
 */
export const normalizeMessage = (message: Message): Message => ({
  ...message,
  isStreaming: message.isStreaming ?? false,
});

/**
 * Converts an API response message to a normalized Message object
 */
export const messageFromResponse = (response: ChatMessageResponse): Message =>
  normalizeMessage({
    ...response,
    isStreaming: false,
  });

/**
 * Compares two messages by their timestamps
 * @returns Negative if first is earlier, positive if second is earlier, 0 if equal
 */
export const compareTimestamps = (first: Message, second: Message): number => {
  const firstValue = first.created_at ? Date.parse(first.created_at) : 0;
  const secondValue = second.created_at ? Date.parse(second.created_at) : 0;
  return firstValue - secondValue;
};
