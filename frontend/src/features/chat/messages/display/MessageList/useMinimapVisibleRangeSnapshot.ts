import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { type MessageId, trustedDurationMilliseconds } from "@/types/semantic-types.gen";
import type { VisibleMessageRange } from "./useVisibleMessageRange";

const SCROLL_RETRY_TIMEOUT_MS = trustedDurationMilliseconds(2000);

type OutlineEntryLike = { messageId: MessageId };

/**
 * Owns the minimap's visible-range snapshot: while open, it follows the
 * latest `visibleMessageRange` (from whichever open transition reaches
 * `open === true` first, including a measurement that only arrives after
 * open) so scrolling the main list live-updates the minimap's coverage bar,
 * clears on close, and drives the bounded anchor-row auto-scroll every time
 * the followed range's leading row changes.
 */
export const useMinimapVisibleRangeSnapshot = (
  open: boolean,
  visibleMessageRange: VisibleMessageRange | null,
  outlineEntries: OutlineEntryLike[],
) => {
  const [visibleRangeSnapshot, setVisibleRangeSnapshot] = useState<VisibleMessageRange | null>(null);
  const snapshotStartMessageIdRef = useRef<MessageId | null>(null);
  const anchorRowRef = useRef<HTMLElement | null>(null);
  const anchorScrolledRef = useRef(false);
  const scrollRetryRafIdRef = useRef<number>(0);
  const scrollRetryDeadlineRef = useRef(0);

  const cancelScrollRetry = useCallback(() => {
    if (scrollRetryRafIdRef.current !== 0) {
      cancelAnimationFrame(scrollRetryRafIdRef.current);
      scrollRetryRafIdRef.current = 0;
    }
  }, []);

  const scrollAnchorIntoView = useCallback(() => {
    cancelScrollRetry();
    scrollRetryDeadlineRef.current = Date.now() + SCROLL_RETRY_TIMEOUT_MS;

    const tryScroll = () => {
      scrollRetryRafIdRef.current = 0;
      if (anchorScrolledRef.current) return;
      const node = anchorRowRef.current;
      if (node) {
        node.scrollIntoView({ block: "center" });
        anchorScrolledRef.current = true;
        return;
      }
      if (Date.now() >= scrollRetryDeadlineRef.current) return;
      scrollRetryRafIdRef.current = requestAnimationFrame(tryScroll);
    };

    scrollRetryRafIdRef.current = requestAnimationFrame(tryScroll);
  }, [cancelScrollRetry]);

  const registerAnchorRow = useCallback(
    (messageId: MessageId) => (node: HTMLElement | null) => {
      if (visibleRangeSnapshot?.startMessageId !== messageId) return;
      // Ref callbacks run before passive effects, so the latch for a new leading row is reset here:
      // let scrollAnchorIntoView fire again instead of staying latched to the previous one.
      if (node && snapshotStartMessageIdRef.current !== messageId) {
        snapshotStartMessageIdRef.current = messageId;
        anchorScrolledRef.current = false;
      }
      anchorRowRef.current = node;
      if (node && !anchorScrolledRef.current) scrollAnchorIntoView();
    },
    [visibleRangeSnapshot, scrollAnchorIntoView],
  );

  // While open, follow the latest measured range (including a measurement that only arrives after
  // open); leaving it unset until a value exists avoids falling back to a range from a previous open.
  const nextSnapshot = open ? (visibleMessageRange ?? visibleRangeSnapshot) : null;
  if (nextSnapshot !== visibleRangeSnapshot) {
    setVisibleRangeSnapshot(nextSnapshot);
  }

  useEffect(() => {
    if (open) return;
    snapshotStartMessageIdRef.current = null;
    anchorRowRef.current = null;
    anchorScrolledRef.current = false;
    cancelScrollRetry();
  }, [open, cancelScrollRetry]);

  useEffect(() => cancelScrollRetry, [cancelScrollRetry]);

  // Boundary rows carry the tracker's actual pixel overlap ratio; every row
  // strictly between them is fully visible by definition and stays at 1.
  const visibleRangeCoverageByMessage = useMemo(() => {
    if (visibleRangeSnapshot === null) return null;
    const ids = outlineEntries.map((entry) => entry.messageId);
    const startIndex = ids.indexOf(visibleRangeSnapshot.startMessageId);
    const endIndex = ids.indexOf(visibleRangeSnapshot.endMessageId);
    if (startIndex === -1 || endIndex === -1 || startIndex > endIndex) return null;
    const rangeIds = ids.slice(startIndex, endIndex + 1);
    const lastOffset = rangeIds.length - 1;
    return new Map(
      rangeIds.map((id, offset) => {
        if (offset === 0) return [id, visibleRangeSnapshot.startCoverage] as const;
        if (offset === lastOffset) return [id, visibleRangeSnapshot.endCoverage] as const;
        return [id, 1] as const;
      }),
    );
  }, [visibleRangeSnapshot, outlineEntries]);

  return { visibleRangeCoverageByMessage, registerAnchorRow };
};
