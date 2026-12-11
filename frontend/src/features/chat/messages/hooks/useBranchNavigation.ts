import { useCallback, useMemo } from "react";
import { extractDisplayText } from "@/features/chat/messages/components/messageItemUtils";
import { findLatestLeafNodeInSubtree, getSiblingNodes } from "@/features/chat/messages/tree";
import type { ChatTree, ChatTreeNode } from "@/types/chat";
import type { MessageId } from "@/types/semantic-types.gen";

const BRANCH_PREVIEW_MAX_CHARACTERS = 32;

export interface BranchNavigationResult {
  hasSiblings: boolean;
  sortedSiblings: ChatTreeNode[];
  currentIndex: number;
  siblingPosition: MessageSiblingPosition | null;
  previousSibling: ChatTreeNode | null;
  nextSibling: ChatTreeNode | null;
  formatPreview: (node: ChatTreeNode) => string;
  selectBranch: (node: ChatTreeNode | null | undefined) => void;
}

export interface UseBranchNavigationProps {
  chatTree: ChatTree;
  messageId: MessageId | null;
  onSelectMessage: (messageId: MessageId | null) => void;
  emptyContentLabel?: string;
}

/**
 * The subset of branch navigation a message item hands down to its header:
 * the adjacent siblings to navigate to and the handler that performs the
 * navigation. Grouped because these three values are always read together.
 */
export interface MessageBranchNavigation {
  previousSiblingNode: ChatTreeNode | null;
  nextSiblingNode: ChatTreeNode | null;
  siblingPosition: MessageSiblingPosition | null;
  onSelectNode: (node: ChatTreeNode | null) => void;
}

export interface MessageSiblingPosition {
  current: number;
  total: number;
}

/**
 * Hook for managing branch navigation in a chat tree
 *
 * Provides utilities for:
 * - Finding and sorting sibling branches
 * - Navigating between branches
 * - Formatting branch previews
 * - Selecting specific branches
 */
export const useBranchNavigation = ({
  chatTree,
  messageId,
  onSelectMessage,
  emptyContentLabel = "Empty content",
}: UseBranchNavigationProps): BranchNavigationResult => {
  const normalizeMessageId = useCallback((value: MessageId | null | undefined): MessageId | null => {
    if (!value) {
      return null;
    }
    return value.trim().length > 0 ? value : null;
  }, []);

  const normalizedMessageId = useMemo(() => normalizeMessageId(messageId), [messageId, normalizeMessageId]);

  // Get sibling nodes and sort them by creation date
  const siblingData = useMemo(() => {
    const siblings = getSiblingNodes(chatTree, normalizedMessageId);
    const hasSiblings = siblings.length > 1;

    const sorted = hasSiblings
      ? [...siblings].sort((first, second) => {
          const firstDate = first.message.created_at ? Date.parse(first.message.created_at) : 0;
          const secondDate = second.message.created_at ? Date.parse(second.message.created_at) : 0;
          return firstDate - secondDate;
        })
      : siblings;

    return { siblings: sorted, hasSiblings };
  }, [chatTree, normalizedMessageId]);

  // Find current index and adjacent siblings
  const navigationData = useMemo(() => {
    const { siblings } = siblingData;
    const currentIndex =
      normalizedMessageId === null
        ? -1
        : siblings.findIndex((sibling) => normalizeMessageId(sibling.message.id) === normalizedMessageId);

    const previousSibling = currentIndex > 0 ? siblings[currentIndex - 1] : null;
    const nextSibling = currentIndex >= 0 && currentIndex < siblings.length - 1 ? siblings[currentIndex + 1] : null;
    const siblingPosition = currentIndex >= 0 ? { current: currentIndex + 1, total: siblings.length } : null;

    return { currentIndex, siblingPosition, previousSibling, nextSibling };
  }, [siblingData, normalizedMessageId, normalizeMessageId]);

  const formatPreview = useCallback(
    (node: ChatTreeNode): string => {
      const content = extractDisplayText(node.message).trim();
      if (!content) {
        return emptyContentLabel;
      }
      if (content.length <= BRANCH_PREVIEW_MAX_CHARACTERS) {
        return content;
      }
      return `${content.slice(0, BRANCH_PREVIEW_MAX_CHARACTERS)}...`;
    },
    [emptyContentLabel],
  );

  const selectBranch = useCallback(
    (node: ChatTreeNode | null | undefined) => {
      if (!node) {
        return;
      }

      const leafId = normalizeMessageId(findLatestLeafNodeInSubtree(node).message.id);
      const nodeId = normalizeMessageId(node.message.id);
      const targetId = leafId ?? nodeId;

      if (targetId) {
        onSelectMessage(targetId);
      }
    },
    [normalizeMessageId, onSelectMessage],
  );

  return {
    hasSiblings: siblingData.hasSiblings,
    sortedSiblings: siblingData.siblings,
    currentIndex: navigationData.currentIndex,
    siblingPosition: navigationData.siblingPosition,
    previousSibling: navigationData.previousSibling,
    nextSibling: navigationData.nextSibling,
    formatPreview,
    selectBranch,
  };
};
