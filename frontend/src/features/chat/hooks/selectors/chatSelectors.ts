import { findLatestLeafNode, flattenChatTree, resolveActiveBranchMessages } from "@/features/chat/messages/tree";
import type { ChatBoundaryKey } from "@/features/chat/shared/chatBoundaryKey";
import type {
  PartTelemetryOutput,
  PartTransitionTelemetryOutput,
  ReasoningPart,
  TextPart,
} from "@/types/api/types.gen";
import type { ChatTree, Message } from "@/types/chat";
import type { MessageId, PartId } from "@/types/semantic-types.gen";

export type StreamBuffer = {
  content: string;
  reasoningText: string;
  answerPartId: PartId;
  reasoningPartId: PartId | null;
  partTelemetry: Map<PartId, PartTelemetryOutput>;
  transitionTelemetry: PartTransitionTelemetryOutput[];
};

export type StreamBuffers = Map<MessageId, StreamBuffer>;

export type AssistantEditContinuationProjection = {
  operationToken: symbol;
  boundaryKey: ChatBoundaryKey;
  sourceMessageId: MessageId;
  editedMessageId: MessageId;
  carriedMessageIds: MessageId[];
};

export type BeginAssistantEditContinuationProjectionInput = AssistantEditContinuationProjection;

// lint: domain-spread-allow - same-context streaming buffer projection preserves message identity
const overlayStreamBuffer = (message: Message, buffer: StreamBuffer): Message => ({
  ...message,
  parts: [
    ...(buffer.content || !buffer.reasoningText
      ? [{ type: "text", text: buffer.content, id: buffer.answerPartId } satisfies TextPart]
      : []),
    ...(buffer.reasoningText
      ? [
          {
            type: "reasoning",
            thinking: buffer.reasoningText,
            ...(buffer.reasoningPartId ? { id: buffer.reasoningPartId } : {}),
          } satisfies ReasoningPart,
        ]
      : []),
  ],
});

/**
 * Overlay stream buffers onto branch messages so streaming content is visible
 * without mutating chatTree on every chunk.
 */
export const overlayStreamBuffers = (
  messages: Message[],
  streamBuffers: ReadonlyMap<MessageId, StreamBuffer>,
): Message[] => {
  if (streamBuffers.size === 0) return messages;

  return messages.map((message) => {
    if (!message.id) return message;

    const buffer = streamBuffers.get(message.id);
    if (!buffer) return message;

    return overlayStreamBuffer(message, buffer);
  });
};

export const selectSaveableMessages = (
  tree: ChatTree,
  streamBuffers: ReadonlyMap<MessageId, StreamBuffer>,
): Message[] => {
  const allMessages = flattenChatTree(tree);
  if (streamBuffers.size === 0) return allMessages;

  return allMessages.map((message) => {
    if (!message.id) return message;
    const buffer = streamBuffers.get(message.id);
    return buffer ? overlayStreamBuffer(message, buffer) : message;
  });
};

/**
 * Select messages for the current branch based on active message ID
 */
export const selectCurrentBranchMessages = (tree: ChatTree, activeId: MessageId | null): Message[] => {
  if (activeId && !tree.nodeMap.has(activeId)) {
    return resolveActiveBranchMessages(tree, null);
  }
  return resolveActiveBranchMessages(tree, activeId);
};

export const selectAssistantEditContinuationCarriedMessageIds = (
  messages: Message[],
  sourceMessageId: MessageId,
): MessageId[] => {
  const sourceIndex = messages.findIndex((message) => message.id === sourceMessageId);
  if (sourceIndex < 0) return [];
  return messages
    .slice(sourceIndex + 1)
    .map((message) => message.id)
    .filter((messageId): messageId is MessageId => Boolean(messageId));
};

export const selectMessagesWithAssistantEditContinuationProjection = (
  tree: ChatTree,
  branchMessages: Message[],
  projection: AssistantEditContinuationProjection | null,
): Message[] => {
  if (!projection || projection.carriedMessageIds.length === 0) return branchMessages;

  const includedMessageIds = new Set(branchMessages.map((message) => message.id).filter(Boolean));
  const carriedMessages = projection.carriedMessageIds.flatMap((messageId) => {
    if (includedMessageIds.has(messageId)) return [];
    const message = tree.nodeMap.get(messageId)?.message;
    return message ? [message] : [];
  });

  if (carriedMessages.length === 0) return branchMessages;
  return [...branchMessages, ...carriedMessages];
};

/**
 * Resolve the active leaf ID, preferring the specified ID if valid, otherwise falling back to latest leaf
 */
export const selectActiveLeafId = (tree: ChatTree, preferredId: MessageId | null | undefined): MessageId | null => {
  if (preferredId !== undefined && preferredId !== null && tree.nodeMap.has(preferredId)) {
    return preferredId;
  }
  return findLatestLeafNode(tree)?.message.id ?? null;
};

/**
 * Determine if the current active message ID should be preserved when loading chat history
 * Returns the ID to use as preferred active ID, or null if it should not be preserved
 */
export const selectPreservedActiveId = (
  tree: ChatTree,
  currentActiveId: MessageId | null,
): MessageId | null | undefined => {
  if (!currentActiveId || !tree.nodeMap.has(currentActiveId)) {
    return undefined;
  }

  const currentNode = tree.nodeMap.get(currentActiveId);
  if (currentNode && currentNode.children.length === 0) {
    // Current active message is still a leaf -> preserve it
    return currentActiveId;
  }

  // If current message now has children, fall through to use findLatestLeafId
  return undefined;
};
