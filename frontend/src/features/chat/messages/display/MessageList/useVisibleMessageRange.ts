import { useCallback, useEffect, useRef, useState } from "react";
import type { VListHandle } from "virtua";
import { useLatestRef } from "@/hooks/useLatestRef";
import type { Message } from "@/types/chat";
import { type MessageId, trustedDurationMilliseconds } from "@/types/semantic-types.gen";

const MEASURE_RETRY_TIMEOUT_MS = trustedDurationMilliseconds(2000);

export type VisibleMessageRange = {
  startMessageId: MessageId;
  endMessageId: MessageId;
  /** Fraction (0, 1] of the start row's pixel height that lies inside the viewport. */
  startCoverage: number;
  /** Fraction (0, 1] of the end row's pixel height that lies inside the viewport. */
  endCoverage: number;
};

export type VisibleRangeGeometry = Pick<
  VListHandle,
  "scrollOffset" | "viewportSize" | "findItemIndex" | "getItemOffset" | "getItemSize"
>;

const computeVisibleMessageRange = (
  geometry: VisibleRangeGeometry,
  messages: Message[],
): VisibleMessageRange | null => {
  const { scrollOffset, viewportSize } = geometry;
  if (messages.length === 0) return null;
  if (!Number.isFinite(scrollOffset) || !Number.isFinite(viewportSize) || viewportSize <= 0) return null;

  const startIndex = geometry.findItemIndex(scrollOffset);
  const endOffset = scrollOffset + viewportSize;
  const endIndexAtBoundary = geometry.findItemIndex(endOffset);
  // findItemIndex returns the nearest item at an offset; when the viewport's
  // bottom edge lands exactly on an item's start (zero intersection area),
  // exclude that boundary item from the range.
  const boundaryItemStartsAtEdge = geometry.getItemOffset(endIndexAtBoundary) === endOffset;
  const endIndex = boundaryItemStartsAtEdge ? endIndexAtBoundary - 1 : endIndexAtBoundary;

  const clampedStart = Math.min(Math.max(startIndex, 0), messages.length - 1);
  const clampedEnd = Math.min(Math.max(endIndex, 0), messages.length - 1);
  if (clampedStart > clampedEnd) return null;

  const startMessage = messages[clampedStart];
  const endMessage = messages[clampedEnd];
  if (!startMessage || !endMessage) return null;

  const rowCoverage = (index: number, viewportStart: number, viewportEnd: number): number => {
    const rowStart = geometry.getItemOffset(index);
    const rowSize = geometry.getItemSize(index);
    if (rowSize <= 0) return 1;
    const rowEnd = rowStart + rowSize;
    const overlapStart = Math.max(rowStart, viewportStart);
    const overlapEnd = Math.min(rowEnd, viewportEnd);
    const overlap = Math.max(0, overlapEnd - overlapStart);
    return Math.min(1, Math.max(0, overlap / rowSize));
  };

  return {
    startMessageId: startMessage.id,
    endMessageId: endMessage.id,
    startCoverage: rowCoverage(clampedStart, scrollOffset, endOffset),
    endCoverage: rowCoverage(clampedEnd, scrollOffset, endOffset),
  };
};

/**
 * Tracks the main VList's visible message range as an atomic snapshot. Reads
 * are driven by VList onScroll notifications plus resize/messages/remount
 * changes, independent of useMessageScroll's follow/pause decision so the
 * latter's early return never stops this measurement.
 */
export const useVisibleMessageRange = (
  messages: Message[],
  vListRef: React.RefObject<VisibleRangeGeometry | null>,
  remountKey: string,
) => {
  const [visibleMessageRange, setVisibleMessageRange] = useState<VisibleMessageRange | null>(null);
  const messagesRef = useLatestRef<Message[]>(messages);
  const retryRafIdRef = useRef<number>(0);
  const retryDeadlineRef = useRef(0);
  const viewportNodeRef = useRef<HTMLElement | null>(null);
  const resizeObserverRef = useRef<ResizeObserver | null>(null);

  const cancelRetry = useCallback(() => {
    if (retryRafIdRef.current !== 0) {
      cancelAnimationFrame(retryRafIdRef.current);
      retryRafIdRef.current = 0;
    }
  }, []);

  const applyRange = useCallback((range: VisibleMessageRange | null) => {
    if (range === null) return;
    setVisibleMessageRange(range);
  }, []);

  const measure = useCallback(() => {
    const list = vListRef.current;
    if (!list) return false;
    const range = computeVisibleMessageRange(list, messagesRef.current);
    if (range === null) return false;
    applyRange(range);
    return true;
  }, [applyRange, vListRef, messagesRef]);

  const scheduleMeasureRetry = useCallback(() => {
    cancelRetry();
    if (retryDeadlineRef.current === 0) {
      retryDeadlineRef.current = Date.now() + MEASURE_RETRY_TIMEOUT_MS;
    }

    const tryMeasure = () => {
      retryRafIdRef.current = 0;
      if (measure()) {
        retryDeadlineRef.current = 0;
        return;
      }
      if (Date.now() >= retryDeadlineRef.current) {
        retryDeadlineRef.current = 0;
        return;
      }
      retryRafIdRef.current = requestAnimationFrame(tryMeasure);
    };

    retryRafIdRef.current = requestAnimationFrame(tryMeasure);
  }, [cancelRetry, measure]);

  const handleScroll = useCallback(() => {
    if (!measure()) scheduleMeasureRetry();
  }, [measure, scheduleMeasureRetry]);

  const viewportRef = useCallback(
    (node: HTMLElement | null) => {
      resizeObserverRef.current?.disconnect();
      resizeObserverRef.current = null;
      viewportNodeRef.current = node;
      if (node === null) return;

      const observer = new ResizeObserver(() => {
        handleScroll();
      });
      observer.observe(node);
      resizeObserverRef.current = observer;
    },
    [handleScroll],
  );

  // biome-ignore lint/correctness/useExhaustiveDependencies: handleScroll reads the latest messages/vListRef via closure; only messages.length/remountKey should retrigger measurement
  useEffect(() => {
    handleScroll();
    return () => {
      cancelRetry();
      retryDeadlineRef.current = 0;
    };
  }, [messages.length, remountKey]);

  useEffect(() => {
    return () => {
      resizeObserverRef.current?.disconnect();
      resizeObserverRef.current = null;
    };
  }, []);

  return {
    visibleMessageRange,
    handleVisibleRangeScroll: handleScroll,
    visibleRangeViewportRef: viewportRef,
  };
};
