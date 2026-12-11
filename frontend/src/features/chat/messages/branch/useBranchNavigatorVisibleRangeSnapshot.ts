import { useEffect, useRef, useState } from "react";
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
  const wasOpenRef = useRef(false);
  const [snapshot, setSnapshot] = useState<VisibleMessageRange | null>(null);

  useEffect(() => {
    const wasOpen = wasOpenRef.current;
    wasOpenRef.current = open;

    if (!open) {
      if (wasOpen) setSnapshot(null);
      return;
    }

    if (visibleMessageRange === null) return;
    setSnapshot(visibleMessageRange);
  }, [open, visibleMessageRange]);

  if (snapshot === null) return null;

  const ids = branchNodes.map((node) => node.message.id).filter((id): id is MessageId => id !== null);
  const startIndex = ids.indexOf(snapshot.startMessageId);
  const endIndex = ids.indexOf(snapshot.endMessageId);
  if (startIndex === -1 || endIndex === -1 || startIndex > endIndex) return null;

  return new Set(ids.slice(startIndex, endIndex + 1));
};
