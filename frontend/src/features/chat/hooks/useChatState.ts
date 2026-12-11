import { useCallback, useEffect, useMemo, useState } from "react";
import { createEmptyChatTree, flattenChatTree } from "@/features/chat/messages/tree";
import type { ChatMessageResponse } from "@/types/api/types.gen";
import type { ChatTree, Message } from "@/types/chat";
import type { OperationError } from "@/types/errors";
import type { MessageId } from "@/types/semantic-types.gen";
import type { PersistedChatMessageStreamPayload } from "../streaming/chatStream.chunks";
import {
  applyCanonicalMessageToTree,
  buildCanonicalChatGraphApply,
  buildTreeFromMessages,
  calculateFallbackActiveId,
  finishStreamingUpdate,
  insertMessage,
  removeMessageAndSiblingsFromChatTree,
  removeMessageFromChatTree,
  updateContent,
  updateMessageIdentifier,
  updateReasoningText,
} from "./internal/chatStateHelpers";
import {
  overlayStreamBuffers,
  selectActiveLeafId,
  selectCurrentBranchMessages,
  selectSaveableMessages,
} from "./selectors/chatSelectors";
import { useAssistantEditContinuationProjection } from "./useAssistantEditContinuationProjection";
import type { MessageOperationState } from "./useChatMessageActionsTypes";
import { useChatStreamBuffers } from "./useChatStreamBuffers";
import type { StreamingGenerationData } from "./useChatStreaming";

export type { BeginAssistantEditContinuationProjectionInput } from "./useAssistantEditContinuationProjection";

const utf8ByteLength = (value: string): number => new TextEncoder().encode(value).byteLength;

const messageTextBytes = (message: Message): number =>
  message.parts.reduce((total, part) => {
    if (part.type === "text" && "text" in part && typeof part.text === "string") {
      return total + utf8ByteLength(part.text);
    }
    if (part.type === "reasoning" && "thinking" in part && typeof part.thinking === "string") {
      return total + utf8ByteLength(part.thinking);
    }
    return total;
  }, 0);

export const useChatState = () => {
  const [chatTree, setChatTree] = useState<ChatTree>(createEmptyChatTree());
  const [memoryAuditEnabled] = useState(() => new URLSearchParams(window.location.search).get("memory-audit") === "1");
  const [activeMessageId, setActiveMessageId] = useState<MessageId | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [streamingMessageId, setStreamingMessageId] = useState<MessageId | null>(null);
  const [error, setError] = useState<OperationError | null>(null);
  const [regeneratingMessageId, setRegeneratingMessageId] = useState<MessageId | null>(null);
  const [resendingMessageId, setResendingMessageId] = useState<MessageId | null>(null);
  const [messageOperationState, setMessageOperationState] = useState<MessageOperationState>({ type: "idle" });
  const [generationFinalizedVersion, setGenerationFinalizedVersion] = useState(0);
  const streamState = useChatStreamBuffers();
  const streamBuffers = streamState.streamBuffers;
  const branchMessages = useMemo(
    () => selectCurrentBranchMessages(chatTree, activeMessageId),
    [chatTree, activeMessageId],
  );
  const projection = useAssistantEditContinuationProjection({ chatTree, branchMessages });
  const messages = useMemo(
    () => overlayStreamBuffers(projection.displayBranchMessages, streamBuffers),
    [projection.displayBranchMessages, streamBuffers],
  );
  const memoryAuditMetrics = useMemo(() => {
    if (!memoryAuditEnabled) return null;
    const treeMessages = flattenChatTree(chatTree);
    let streamContentBytes = 0;
    let streamReasoningBytes = 0;
    for (const buffer of streamBuffers.values()) {
      streamContentBytes += utf8ByteLength(buffer.content);
      streamReasoningBytes += utf8ByteLength(buffer.reasoningText);
    }
    return {
      chatTreeMessageCount: treeMessages.length,
      chatTreeTextBytes: treeMessages.reduce((total, message) => total + messageTextBytes(message), 0),
      visibleMessageCount: messages.length,
      visibleMessageTextBytes: messages.reduce((total, message) => total + messageTextBytes(message), 0),
      streamBufferContentBytes: streamContentBytes,
      streamBufferReasoningBytes: streamReasoningBytes,
    };
  }, [chatTree, memoryAuditEnabled, messages, streamBuffers]);

  useEffect(() => {
    if (!memoryAuditMetrics) return;
    const root = document.documentElement;
    root.dataset.memoryAuditChatTreeMessageCount = String(memoryAuditMetrics.chatTreeMessageCount);
    root.dataset.memoryAuditChatTreeTextBytes = String(memoryAuditMetrics.chatTreeTextBytes);
    root.dataset.memoryAuditVisibleMessageCount = String(memoryAuditMetrics.visibleMessageCount);
    root.dataset.memoryAuditVisibleMessageTextBytes = String(memoryAuditMetrics.visibleMessageTextBytes);
    root.dataset.memoryAuditStreamBufferContentBytes = String(memoryAuditMetrics.streamBufferContentBytes);
    root.dataset.memoryAuditStreamBufferReasoningBytes = String(memoryAuditMetrics.streamBufferReasoningBytes);
    return () => {
      root.removeAttribute("data-memory-audit-chat-tree-message-count");
      root.removeAttribute("data-memory-audit-chat-tree-text-bytes");
      root.removeAttribute("data-memory-audit-visible-message-count");
      root.removeAttribute("data-memory-audit-visible-message-text-bytes");
      root.removeAttribute("data-memory-audit-stream-buffer-content-bytes");
      root.removeAttribute("data-memory-audit-stream-buffer-reasoning-bytes");
    };
  }, [memoryAuditMetrics]);
  const saveableMessages = useMemo(() => selectSaveableMessages(chatTree, streamBuffers), [chatTree, streamBuffers]);
  const applyChatTree = useCallback((tree: ChatTree, preferredActiveId?: MessageId | null) => {
    const resolvedActiveId = selectActiveLeafId(tree, preferredActiveId);
    setChatTree(tree);
    setActiveMessageId(resolvedActiveId);
  }, []);
  const loadChatHistory = useCallback(
    (messages: ChatMessageResponse[], preferredActiveId?: MessageId | null) => {
      const canonicalApply = buildCanonicalChatGraphApply(messages, activeMessageId, preferredActiveId);
      setChatTree(canonicalApply.tree);
      setActiveMessageId(canonicalApply.activeMessageId);
      projection.resetAssistantEditContinuationProjection();
      streamState.clearStreamBuffers();
    },
    [activeMessageId, projection, streamState],
  );
  const addMessage = useCallback((message: Message) => {
    setChatTree((prevTree) => insertMessage(prevTree, message));
    if (message.id) {
      setActiveMessageId(message.id);
    }
  }, []);
  const updateMessageContent = useCallback(
    (messageId: MessageId, content: string) => {
      streamState.updateMessageContentBuffer(messageId, content);
      setChatTree((prevTree) =>
        prevTree.nodeMap.has(messageId) ? prevTree : updateContent(prevTree, messageId, content),
      );
    },
    [streamState],
  );
  const updateMessageReasoning = useCallback(
    (messageId: MessageId, reasoningText: string) => {
      streamState.updateMessageReasoningBuffer(messageId, reasoningText);
      setChatTree((prevTree) =>
        prevTree.nodeMap.has(messageId) ? prevTree : updateReasoningText(prevTree, messageId, reasoningText),
      );
    },
    [streamState],
  );

  const finishStreaming = useCallback(
    (messageId: MessageId, data: StreamingGenerationData) => {
      setChatTree((prevTree) => {
        const buffer = streamBuffers.get(messageId) ?? streamState.streamBuffersRef.current.get(messageId);
        return finishStreamingUpdate(prevTree, messageId, data, buffer);
      });
      streamState.removeStreamBuffer(messageId);
      setGenerationFinalizedVersion((current) => current + 1);
    },
    [streamBuffers, streamState],
  );

  const removeMessage = useCallback(
    (messageId: MessageId) => {
      const fallbackActiveId = calculateFallbackActiveId(chatTree, messageId);
      setChatTree((prevTree) => removeMessageFromChatTree(prevTree, messageId));
      setActiveMessageId((current) => {
        if (current === messageId) {
          return fallbackActiveId;
        }
        return current;
      });
      streamState.removeStreamBuffer(messageId);
    },
    [chatTree, streamState],
  );
  const removeMessageWithSiblings = useCallback(
    (messageId: MessageId) => {
      const node = chatTree.nodeMap.get(messageId);
      const fallbackActiveId = node?.message.parent_chat_message_id ?? null;
      setChatTree((prevTree) => removeMessageAndSiblingsFromChatTree(prevTree, messageId));
      setActiveMessageId(fallbackActiveId);
      streamState.removeStreamBuffer(messageId);
    },
    [chatTree, streamState],
  );
  const clearAllMessages = useCallback(() => {
    setChatTree((current) => {
      if (
        current.roots.length === 0 &&
        current.nodeMap.size === 0 &&
        (current.flatMessages?.length ?? 0) === 0 &&
        (current.latestLeafId ?? null) === null
      ) {
        return current;
      }
      return createEmptyChatTree();
    });
    setActiveMessageId((current) => (current === null ? current : null));
    projection.resetAssistantEditContinuationProjection();
    streamState.clearStreamBuffers();
  }, [projection, streamState]);
  const loadMessages = useCallback(
    (newMessages: Message[]) => {
      const tree = buildTreeFromMessages(newMessages);
      applyChatTree(tree);
      projection.resetAssistantEditContinuationProjection();
      streamState.clearStreamBuffers();
    },
    [applyChatTree, projection, streamState],
  );
  const updateMessageId = useCallback(
    (oldId: MessageId, newId: MessageId) => {
      setChatTree((prevTree) => {
        const newTree = updateMessageIdentifier(prevTree, oldId, newId);
        // Update activeMessageId in the same state update batch
        setActiveMessageId((current) => {
          if (current === oldId) {
            return newId;
          }
          return current;
        });
        return newTree;
      });
      streamState.updateStreamBufferId(oldId, newId);
    },
    [streamState],
  );
  const applyCanonicalMessage = useCallback(
    (optimisticId: MessageId, message: ChatMessageResponse | PersistedChatMessageStreamPayload) => {
      setChatTree((prevTree) => applyCanonicalMessageToTree(prevTree, optimisticId, message));
      if (message.id && message.id !== optimisticId) {
        setActiveMessageId((current) => (current === optimisticId ? message.id : current));
      }
    },
    [],
  );
  const resetState = useCallback(() => {
    setIsLoading((current) => (current ? false : current));
    setStreamingMessageId((current) => (current === null ? current : null));
    setError((current) => (current === null ? current : null));
    setRegeneratingMessageId((current) => (current === null ? current : null));
    setResendingMessageId((current) => (current === null ? current : null));
    setMessageOperationState((current) => (current.type === "idle" ? current : { type: "idle" }));
    projection.resetAssistantEditContinuationProjection();
    streamState.clearStreamBuffers();
  }, [projection, streamState]);

  return {
    chatTree,
    activeMessageId,
    messages,
    activeBranchMessages: branchMessages,
    saveableMessages,
    ...projection,
    generationFinalizedVersion,
    isLoading,
    streamingMessageId,
    error,
    regeneratingMessageId,
    resendingMessageId,
    messageOperationState,
    setActiveMessageId,
    setIsLoading,
    setStreamingMessageId,
    setError,
    setRegeneratingMessageId,
    setResendingMessageId,
    setMessageOperationState,
    addMessage,
    initializeStreamBuffer: streamState.initializeStreamBuffer,
    setReasoningPartId: streamState.setReasoningPartId,
    updateMessageContent,
    updateMessageReasoning,
    finishStreaming,
    removeMessage,
    removeMessageWithSiblings,
    clearAllMessages,
    loadMessages,
    loadChatHistory,
    updateMessageId,
    applyCanonicalMessage,
    resetState,
  };
};
