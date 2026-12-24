import { type RefObject, useCallback, useLayoutEffect, useRef } from "react";
import type { VListHandle } from "virtua";
import { FOLLOW_RESTORE_RETRY_FRAMES } from "./useMessageScroll.helpers";

interface MessageFollowSchedulerParams {
  messagesLengthRef: RefObject<number>;
  shouldFollowRef: RefObject<boolean>;
  vListRef: RefObject<VListHandle | null>;
}

export const useMessageFollowScheduler = ({
  messagesLengthRef,
  shouldFollowRef,
  vListRef,
}: MessageFollowSchedulerParams) => {
  const pendingScrollAfterFollowRestoreRef = useRef(false);
  const rafIdRef = useRef<number>(0);
  const initialScrollRafIdRef = useRef<number>(0);
  const initialScrollFramesRemainingRef = useRef(0);
  const followRetryRafIdRef = useRef<number>(0);
  const followRetryFramesRemainingRef = useRef(0);

  const scrollToBottomNow = useCallback((): boolean => {
    const len = messagesLengthRef.current;
    const list = vListRef.current;
    if (len === 0 || !list) {
      return false;
    }

    list.scrollToIndex(len - 1, { align: "end" });
    return true;
  }, [messagesLengthRef, vListRef]);

  const cancelFollowRetry = useCallback(() => {
    if (followRetryRafIdRef.current !== 0) {
      cancelAnimationFrame(followRetryRafIdRef.current);
      followRetryRafIdRef.current = 0;
    }
  }, []);

  const clearPendingFollowRestore = useCallback(() => {
    pendingScrollAfterFollowRestoreRef.current = false;
    followRetryFramesRemainingRef.current = 0;
    cancelFollowRetry();
  }, [cancelFollowRetry]);

  // Returns whether pending follow restoration is complete.
  const tryPendingFollowScroll = useCallback((): boolean => {
    if (!pendingScrollAfterFollowRestoreRef.current) return true;
    if (!shouldFollowRef.current) return false;

    if (!scrollToBottomNow()) {
      return false;
    }

    return false;
  }, [scrollToBottomNow, shouldFollowRef]);

  const schedulePendingFollowRetry = useCallback(
    function schedule() {
      if (!pendingScrollAfterFollowRestoreRef.current) return;
      if (!shouldFollowRef.current) return;
      if (followRetryRafIdRef.current !== 0) return;

      if (followRetryFramesRemainingRef.current <= 0) {
        followRetryFramesRemainingRef.current = FOLLOW_RESTORE_RETRY_FRAMES;
      }

      followRetryRafIdRef.current = requestAnimationFrame(() => {
        followRetryRafIdRef.current = 0;
        if (tryPendingFollowScroll()) return;

        followRetryFramesRemainingRef.current -= 1;
        if (followRetryFramesRemainingRef.current > 0) {
          schedule();
          return;
        }

        clearPendingFollowRestore();
      });
    },
    [clearPendingFollowRestore, shouldFollowRef, tryPendingFollowScroll],
  );

  // Deduplicates scroll requests and re-checks follow state immediately before executing.
  const scheduleScrollToBottom = useCallback(() => {
    if (rafIdRef.current !== 0) return;
    rafIdRef.current = requestAnimationFrame(() => {
      rafIdRef.current = 0;
      if (!shouldFollowRef.current) return;
      if (pendingScrollAfterFollowRestoreRef.current) {
        if (!tryPendingFollowScroll()) {
          schedulePendingFollowRetry();
        }
        return;
      }
      if (scrollToBottomNow()) {
        return;
      }
      schedulePendingFollowRetry();
    });
  }, [schedulePendingFollowRetry, scrollToBottomNow, shouldFollowRef, tryPendingFollowScroll]);

  const scheduleInitialScrollToBottom = useCallback(() => {
    if (initialScrollRafIdRef.current !== 0) return;
    if (initialScrollFramesRemainingRef.current <= 0) {
      initialScrollFramesRemainingRef.current = FOLLOW_RESTORE_RETRY_FRAMES;
    }

    const retry = () => {
      initialScrollRafIdRef.current = 0;
      if (scrollToBottomNow()) {
        initialScrollFramesRemainingRef.current = 0;
        return;
      }

      initialScrollFramesRemainingRef.current -= 1;
      if (initialScrollFramesRemainingRef.current > 0) {
        initialScrollRafIdRef.current = requestAnimationFrame(retry);
      }
    };

    initialScrollRafIdRef.current = requestAnimationFrame(retry);
  }, [scrollToBottomNow]);

  const scrollToBottom = useCallback(() => {
    if (!shouldFollowRef.current) return;
    scrollToBottomNow();
  }, [scrollToBottomNow, shouldFollowRef]);

  useLayoutEffect(() => {
    return () => {
      if (rafIdRef.current !== 0) {
        cancelAnimationFrame(rafIdRef.current);
      }
      if (initialScrollRafIdRef.current !== 0) {
        cancelAnimationFrame(initialScrollRafIdRef.current);
      }
      cancelFollowRetry();
    };
  }, [cancelFollowRetry]);

  return {
    pendingScrollAfterFollowRestoreRef,
    schedulePendingFollowRetry,
    scheduleInitialScrollToBottom,
    scheduleScrollToBottom,
    scrollToBottom,
    tryPendingFollowScroll,
  };
};
