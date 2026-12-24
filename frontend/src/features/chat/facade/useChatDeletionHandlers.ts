import type { QueryClient } from "@tanstack/react-query";
import type { RefObject } from "react";
import { useCallback } from "react";
import { CACHE_KEYS } from "@/constants/cache";
import { findLatestLeafNodeInSubtree } from "@/features/chat/messages/tree";
import type { ChatTree, Message } from "@/types/chat";
import type { MessageId, SessionId } from "@/types/semantic-types.gen";
import { chatSessionService } from "../sessions/chatSessionService";

/**
 * Check if a message is a descendant of another message
 */
const isDescendant = (tree: ChatTree, ancestorId: MessageId, messageId: MessageId | null): boolean => {
  if (!messageId) return false;

  let current = tree.nodeMap.get(messageId);
  while (current) {
    const parentChatMessageId = current.message.parent_chat_message_id;
    if (parentChatMessageId === ancestorId) return true;
    if (!parentChatMessageId) return false;
    current = tree.nodeMap.get(parentChatMessageId);
  }
  return false;
};

/**
 * Find the best active message after deletion
 * Returns the latest leaf among remaining siblings, or parent if no siblings
 */
const findActiveMessageAfterDeletion = (
  tree: ChatTree,
  deletedMessageId: MessageId,
  parentChatMessageId: MessageId | null,
): MessageId | null => {
  if (!parentChatMessageId) return null;

  const parentNode = tree.nodeMap.get(parentChatMessageId);
  if (!parentNode) return null;

  // Find siblings (excluding the deleted message)
  const siblings = parentNode.children.filter((child) => child.message.id !== deletedMessageId);

  if (siblings.length > 0) {
    // Return the latest leaf among siblings
    const latestSibling = siblings.reduce((latest, current) => {
      const latestTime = new Date(latest.message.created_at || 0).getTime();
      const currentTime = new Date(current.message.created_at || 0).getTime();
      return currentTime > latestTime ? current : latest;
    });
    return findLatestLeafNodeInSubtree(latestSibling).message.id || latestSibling.message.id || null;
  }

  // No siblings remaining, return parent
  return parentChatMessageId;
};

interface UseChatDeletionHandlersParams {
  currentSessionId: SessionId | undefined;
  isTempMode: boolean;
  allMessages: Message[];
  activeMessageId: MessageId | null;
  chatTree: ChatTree;
  pendingActiveMessageIdAfterDeleteRef: RefObject<MessageId | null | undefined>;
  removeMessage: (messageId: MessageId) => void;
  removeMessageWithSiblings: (messageId: MessageId) => void;
  queryClient: QueryClient;
  handleSuccess: (message: string) => void;
  handleError: (error: unknown, message: string) => void;
  t: (key: string) => string;
}

export const useChatDeletionHandlers = (params: UseChatDeletionHandlersParams) => {
  const {
    currentSessionId,
    isTempMode,
    allMessages,
    activeMessageId,
    chatTree,
    pendingActiveMessageIdAfterDeleteRef,
    removeMessage,
    removeMessageWithSiblings,
    queryClient,
    handleSuccess,
    handleError,
    t,
  } = params;

  const handleDeleteMessage = useCallback(
    async (messageId: MessageId) => {
      if (isTempMode || !currentSessionId) {
        removeMessage(messageId);
        handleSuccess(t("chat.delete.success"));
        return;
      }

      try {
        const deletedMessage = allMessages.find((msg) => msg.id === messageId);
        const parentChatMessageId = deletedMessage?.parent_chat_message_id || null;

        // Check if the active message will be deleted
        const activeWillBeDeleted = activeMessageId === messageId || isDescendant(chatTree, messageId, activeMessageId);

        if (activeWillBeDeleted) {
          // Find the best active message after deletion (latest leaf among remaining siblings or parent)
          pendingActiveMessageIdAfterDeleteRef.current = findActiveMessageAfterDeletion(
            chatTree,
            messageId,
            parentChatMessageId,
          );
        }

        await chatSessionService.deleteMessage(currentSessionId, messageId);

        await queryClient.invalidateQueries({ queryKey: CACHE_KEYS.CHAT_HISTORY(currentSessionId) });
        await queryClient.invalidateQueries({ queryKey: CACHE_KEYS.CHAT_SESSIONS });

        handleSuccess(t("chat.delete.success"));
      } catch (error) {
        handleError(error, t("chat.delete.failed"));
        pendingActiveMessageIdAfterDeleteRef.current = undefined;
      }
    },
    [
      currentSessionId,
      allMessages,
      activeMessageId,
      chatTree,
      queryClient,
      handleSuccess,
      handleError,
      removeMessage,
      t,
      pendingActiveMessageIdAfterDeleteRef,
      isTempMode,
    ],
  );

  const handleDeleteMessageWithSiblings = useCallback(
    async (messageId: MessageId) => {
      if (isTempMode || !currentSessionId) {
        removeMessageWithSiblings(messageId);
        handleSuccess(t("chat.delete.success"));
        return;
      }

      try {
        const targetMessage = allMessages.find((msg) => msg.id === messageId);
        const parentChatMessageId = targetMessage?.parent_chat_message_id ?? null;

        // After deleting all siblings, parent will have no children
        // Navigate to parent itself (it becomes a leaf)
        pendingActiveMessageIdAfterDeleteRef.current = parentChatMessageId;

        await chatSessionService.deleteBranch(currentSessionId, messageId);

        await queryClient.invalidateQueries({ queryKey: CACHE_KEYS.CHAT_HISTORY(currentSessionId) });
        await queryClient.invalidateQueries({ queryKey: CACHE_KEYS.CHAT_SESSIONS });

        handleSuccess(t("chat.delete.success"));
      } catch (error) {
        handleError(error, t("chat.delete.failed"));
        pendingActiveMessageIdAfterDeleteRef.current = undefined;
      }
    },
    [
      currentSessionId,
      allMessages,
      queryClient,
      handleSuccess,
      handleError,
      removeMessageWithSiblings,
      t,
      pendingActiveMessageIdAfterDeleteRef,
      isTempMode,
    ],
  );

  return {
    handleDeleteMessage,
    handleDeleteMessageWithSiblings,
  };
};
