import { useCallback, useRef } from "react";
import { USER_SCROLL_INTENT_WINDOW_MS } from "./useMessageScroll.helpers";

type PausedScrollRestoreCancel = { cancel: () => void };

/**
 * Tracks pending "scroll notification" evidence for useMessageScroll's onScroll handler:
 * wheel/touch user gestures and programmatic navigation jumps (prev/next message) both
 * supply evidence that a resulting offset change is attributable, rather than incidental
 * (e.g. a remote/streaming content resize). Consuming a unit of evidence returns which
 * kind it was so callers needing user-only semantics (paused-scroll cancellation) can
 * still distinguish, while onScroll's active-notification check treats both uniformly.
 */
export const useScrollIntentTracking = (pausedScrollRestore: PausedScrollRestoreCancel) => {
  const userIntentUntilRef = useRef(0);
  const pendingUserScrollIntentCountRef = useRef(0);
  // Set immediately before a programmatic scrollToIndex (e.g. prev/next message jump) so
  // the resulting onScroll(offset) call is attributable evidence, the same way wheel/touch
  // events supply evidence for user-driven scrolling.
  const pendingNavigationIntentCountRef = useRef(0);

  const hasUserScrollIntent = useCallback(() => userIntentUntilRef.current > Date.now(), []);

  const handleUserScrollIntent = useCallback(() => {
    pausedScrollRestore.cancel();
    pendingUserScrollIntentCountRef.current += 1;
    userIntentUntilRef.current = Date.now() + USER_SCROLL_INTENT_WINDOW_MS;
  }, [pausedScrollRestore]);

  // Called immediately before a programmatic scrollToIndex driven by relative message
  // navigation. Does not touch pausedScrollRestore directly: the subsequent onScroll(offset)
  // call is what owns pausing and the restored offset, so an in-flight paused-position
  // restore is not cancelled here for a jump that turns out not to leave the bottom.
  const handleProgrammaticNavigationIntent = useCallback(() => {
    pendingNavigationIntentCountRef.current += 1;
  }, []);

  // Consumes one unit of whichever pending scroll notification is available, and reports
  // whether there was attributable evidence at all.
  const consumeActiveScrollNotification = useCallback((): boolean => {
    const hasEvidence =
      hasUserScrollIntent() ||
      pendingUserScrollIntentCountRef.current > 0 ||
      pendingNavigationIntentCountRef.current > 0;
    if (!hasEvidence) return false;
    if (pendingUserScrollIntentCountRef.current > 0) pendingUserScrollIntentCountRef.current -= 1;
    if (pendingNavigationIntentCountRef.current > 0) pendingNavigationIntentCountRef.current -= 1;
    return true;
  }, [hasUserScrollIntent]);

  // Consumes one unit of pending evidence while already paused, for updating the
  // restored paused-scroll offset from either a user gesture or a programmatic jump.
  const consumePausedScrollUpdateEvidence = useCallback((): boolean => {
    if (pendingUserScrollIntentCountRef.current > 0) {
      pendingUserScrollIntentCountRef.current -= 1;
      return true;
    }
    if (pendingNavigationIntentCountRef.current > 0) {
      pendingNavigationIntentCountRef.current -= 1;
      return true;
    }
    return false;
  }, []);

  return {
    handleUserScrollIntent,
    handleProgrammaticNavigationIntent,
    consumeActiveScrollNotification,
    consumePausedScrollUpdateEvidence,
  };
};
