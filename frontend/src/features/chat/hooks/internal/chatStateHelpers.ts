import { v4 as uuidv4 } from "uuid";
import {
  buildChatTreeFromApiMessages,
  buildChatTreeFromMessages,
  findLatestLeafNodeInSubtree,
  insertMessageIntoTree,
  removeMessageAndSiblingsFromTree,
  removeMessageFromTree,
  updateMessageIdInTree,
  updateMessageInTree,
} from "@/features/chat/messages/tree";
import type { ChatMessageResponse, ReasoningPart, TextPart } from "@/types/api/types.gen";
import type { ChatTree, Message } from "@/types/chat";
import { type MessageId, parsePartId } from "@/types/semantic-types.gen";
import type { PersistedChatMessageStreamPayload } from "../../streaming/chatStream.chunks";
import type { StreamBuffer } from "../selectors/chatSelectors";
import { selectActiveLeafId, selectPreservedActiveId } from "../selectors/chatSelectors";
import type { StreamingGenerationData } from "../useChatStreaming";

/**
 * Build chat tree from API response messages (flat format)
 */
const buildTreeFromApi = (messages: ChatMessageResponse[]): ChatTree => {
  return buildChatTreeFromApiMessages(messages);
};

export type CanonicalChatGraphApply = {
  tree: ChatTree;
  activeMessageId: MessageId | null;
};

export const buildCanonicalChatGraphApply = (
  messages: ChatMessageResponse[],
  currentActiveId: MessageId | null,
  preferredActiveId?: MessageId | null,
): CanonicalChatGraphApply => {
  const tree = buildTreeFromApi(messages);
  const resolvedPreferredId =
    preferredActiveId === undefined ? selectPreservedActiveId(tree, currentActiveId) : preferredActiveId;
  return {
    tree,
    activeMessageId: selectActiveLeafId(tree, resolvedPreferredId),
  };
};

/**
 * Build chat tree from message array
 */
export const buildTreeFromMessages = (messages: Message[]): ChatTree => {
  return buildChatTreeFromMessages(messages);
};

/**
 * Insert a message into the tree immutably
 */
export const insertMessage = (tree: ChatTree, message: Message): ChatTree => {
  return insertMessageIntoTree(tree, message);
};

/**
 * Update message content immutably
 */
export const updateContent = (tree: ChatTree, messageId: MessageId, content: string): ChatTree => {
  return updateMessageInTree(tree, messageId, (msg) => ({
    ...msg,
    text_content: content,
    parts: msg.parts.map((p) => (p.type === "text" ? { ...p, text: content } : p)),
  }));
};

/**
 * Update the aggregate reasoning part immutably while streaming.
 */
export const updateReasoningText = (tree: ChatTree, messageId: MessageId, reasoningText: string): ChatTree => {
  return updateMessageInTree(tree, messageId, (msg) => ({
    ...msg,
    parts: [
      ...msg.parts.filter((part) => part.type !== "reasoning"),
      { type: "reasoning", thinking: reasoningText } satisfies ReasoningPart,
    ],
  }));
};

/**
 * Finish streaming and update generation fields immutably.
 * If a StreamBuffer is provided, its content/reasoningText are flushed into the tree atomically.
 * Parts include stable IDs from the buffer so that telemetry keys match.
 */
export const finishStreamingUpdate = (
  tree: ChatTree,
  messageId: MessageId,
  data: StreamingGenerationData,
  buffer?: StreamBuffer,
): ChatTree => {
  const resolvedBuffer =
    buffer ??
    (data.final_content !== undefined || data.final_reasoning !== undefined
      ? {
          content: data.final_content ?? "",
          reasoningText: data.final_reasoning ?? "",
          answerPartId: parsePartId(uuidv4()),
          reasoningPartId: data.final_reasoning ? parsePartId(uuidv4()) : null,
          partTelemetry: new Map(),
          transitionTelemetry: [],
        }
      : undefined);
  const updatedTree = updateMessageInTree(tree, messageId, (msg) => {
    let finalParts = msg.parts;
    if (resolvedBuffer !== undefined) {
      const parts: Array<TextPart | ReasoningPart> = [];
      if (resolvedBuffer.reasoningText) {
        const reasoningId = resolvedBuffer.reasoningPartId ?? parsePartId(uuidv4());
        parts.push({ type: "reasoning", thinking: resolvedBuffer.reasoningText, id: reasoningId });
      }
      if (resolvedBuffer.content || !resolvedBuffer.reasoningText) {
        parts.push({ type: "text", text: resolvedBuffer.content, id: resolvedBuffer.answerPartId });
      }
      finalParts = parts;
    }
    return {
      ...msg,
      parts: finalParts,
      isStreaming: false,
      generation_request: data.generation_request ?? null,
      generation_result: data.generation_result ?? null,
      generation_telemetry: data.generation_telemetry ?? null,
      localPartialFailure: data.local_partial_failure
        ? {
            sessionId: data.local_partial_failure.session_id,
            actionId: data.local_partial_failure.action_id,
          }
        : undefined,
    };
  });
  return updatedTree;
};

/**
 * Remove a message from the tree immutably
 */
export const removeMessageFromChatTree = (tree: ChatTree, messageId: MessageId): ChatTree => {
  return removeMessageFromTree(tree, messageId);
};

/**
 * Remove a message and all its siblings (and their descendants) from the tree immutably
 */
export const removeMessageAndSiblingsFromChatTree = (tree: ChatTree, messageId: MessageId): ChatTree => {
  return removeMessageAndSiblingsFromTree(tree, messageId);
};

/**
 * Update message ID immutably
 */
export const updateMessageIdentifier = (tree: ChatTree, oldId: MessageId, newId: MessageId): ChatTree => {
  return updateMessageIdInTree(tree, oldId, newId);
};

export const applyCanonicalMessageToTree = (
  tree: ChatTree,
  optimisticId: MessageId,
  canonicalMessage: ChatMessageResponse | PersistedChatMessageStreamPayload,
): ChatTree => {
  const canonicalId = canonicalMessage.id ?? optimisticId;
  const withCanonicalId = canonicalId === optimisticId ? tree : updateMessageIdInTree(tree, optimisticId, canonicalId);
  return updateMessageInTree(withCanonicalId, canonicalId, () => canonicalMessage);
};

/**
 * Calculate fallback active ID when removing a message
 * Returns the latest leaf among remaining siblings, or parent if no siblings
 */
export const calculateFallbackActiveId = (tree: ChatTree, messageId: MessageId): MessageId | null => {
  const node = tree.nodeMap.get(messageId);
  const parentChatMessageId = node?.message.parent_chat_message_id ?? null;

  if (!parentChatMessageId) return null;

  const parentNode = tree.nodeMap.get(parentChatMessageId);
  if (!parentNode) return null;

  // Find siblings (excluding the deleted message)
  const siblings = parentNode.children.filter((child) => child.message.id !== messageId);

  if (siblings.length > 0) {
    // Return the latest leaf among siblings
    const latestSibling = siblings.reduce((latest, current) => {
      const latestTime = new Date(latest.message.created_at || 0).getTime();
      const currentTime = new Date(current.message.created_at || 0).getTime();
      return currentTime > latestTime ? current : latest;
    });
    return findLatestLeafNodeInSubtree(latestSibling).message.id;
  }

  // No siblings remaining, return parent
  return parentChatMessageId;
};
