import { useState } from "react";
import type { VisibleMessageRange } from "@/features/chat/messages/display/MessageList/useVisibleMessageRange";
import type { ChatTreeNode } from "@/types/chat";
import type { MessageId } from "@/types/semantic-types.gen";

/**
 * Mirrors useMinimapVisibleRangeSnapshot's open-gated tracking: while the popover is
 * closed, no snapshot is held (matching the "only compute while open" optimization),
 * and on open it follows the latest visibleMessageRange, including one that only
 * arrives after open.
 */
export const useBranchNavigatorVisibleRangeSnapshot = (
  open: boolean,
  visibleMessageRange: VisibleMessageRange | null,
  branchNodes: ChatTreeNode[],
): Set<MessageId> | null => {
  const [snapshot, setSnapshot] = useState<VisibleMessageRange | null>(null);

  const nextSnapshot = open ? (visibleMessageRange ?? snapshot) : null;
  if (nextSnapshot !== snapshot) {
    setSnapshot(nextSnapshot);
  }

  if (snapshot === null) return null;

  const ids = branchNodes.map((node) => node.message.id).filter((id): id is MessageId => id !== null);
  const startIndex = ids.indexOf(snapshot.startMessageId);
  const endIndex = ids.indexOf(snapshot.endMessageId);
  if (startIndex === -1 || endIndex === -1 || startIndex > endIndex) return null;

  return new Set(ids.slice(startIndex, endIndex + 1));
};
