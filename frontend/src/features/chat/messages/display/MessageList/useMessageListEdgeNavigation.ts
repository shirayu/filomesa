import { useCallback } from "react";
import type { VListHandle } from "virtua";

export type MessageListEdge = "first" | "last";

type UseMessageListEdgeNavigationOptions = {
  totalCount: number;
  vListRef: React.RefObject<Pick<VListHandle, "scrollToIndex"> | null>;
  onProgrammaticNavigationIntent: () => void;
  onNavigationCursorReset: () => void;
};

/**
 * Scrolls the VList to the first or last row. Unlike the follow-aware
 * scrollToBottom, this works while auto-follow is paused, and it discards the
 * relative-navigation cursor so the next previous/next step does not resume
 * from the pre-jump position.
 */
export const useMessageListEdgeNavigation = ({
  totalCount,
  vListRef,
  onProgrammaticNavigationIntent,
  onNavigationCursorReset,
}: UseMessageListEdgeNavigationOptions) =>
  useCallback(
    (edge: MessageListEdge) => {
      if (totalCount <= 0) return;
      onProgrammaticNavigationIntent();
      if (edge === "first") vListRef.current?.scrollToIndex(0, { align: "start" });
      else vListRef.current?.scrollToIndex(totalCount - 1, { align: "end" });
      onNavigationCursorReset();
    },
    [totalCount, vListRef, onProgrammaticNavigationIntent, onNavigationCursorReset],
  );
