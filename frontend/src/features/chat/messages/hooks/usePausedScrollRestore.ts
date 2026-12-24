import { type RefObject, useCallback, useLayoutEffect, useMemo, useRef } from "react";
import type { VListHandle } from "virtua";
import { retryEachFrame } from "@/utils/animationFrameRetry";
import { FOLLOW_RESTORE_RETRY_FRAMES } from "./useMessageScroll.helpers";

type UsePausedScrollRestoreOptions = {
  shouldFollowRef: RefObject<boolean>;
  vListRef: RefObject<VListHandle | null>;
};

export const usePausedScrollRestore = ({ shouldFollowRef, vListRef }: UsePausedScrollRestoreOptions) => {
  const pausedScrollOffsetRef = useRef<number | null>(null);
  const restoreRafIdRef = useRef<number | null>(null);
  const restoreFramesRef = useRef(0);

  const cancel = useCallback(() => {
    if (restoreRafIdRef.current !== null) {
      cancelAnimationFrame(restoreRafIdRef.current);
      restoreRafIdRef.current = null;
    }
    restoreFramesRef.current = 0;
  }, []);

  const rememberPauseOffset = useCallback(
    (offset: number | null) => {
      pausedScrollOffsetRef.current = offset;
      cancel();
    },
    [cancel],
  );

  const updateFromUserScroll = useCallback(
    (offset: number) => {
      pausedScrollOffsetRef.current = offset;
      cancel();
    },
    [cancel],
  );

  const clear = useCallback(() => {
    pausedScrollOffsetRef.current = null;
    cancel();
  }, [cancel]);

  const restoreNow = useCallback(
    (force = false) => {
      if (shouldFollowRef.current) return;
      const targetOffset = pausedScrollOffsetRef.current;
      const list = vListRef.current;
      if (targetOffset === null || !list) return;

      if (force || !Number.isFinite(list.scrollOffset) || Math.abs(list.scrollOffset - targetOffset) > 1) {
        list.scrollTo?.(targetOffset);
      }
    },
    [shouldFollowRef, vListRef],
  );

  const schedule = useCallback(() => {
    if (shouldFollowRef.current || pausedScrollOffsetRef.current === null) return;
    if (restoreRafIdRef.current !== null) return;
    if (restoreFramesRef.current <= 0) restoreFramesRef.current = FOLLOW_RESTORE_RETRY_FRAMES;

    retryEachFrame(restoreRafIdRef, null, () => {
      if (shouldFollowRef.current || pausedScrollOffsetRef.current === null) {
        restoreFramesRef.current = 0;
        return false;
      }

      restoreNow();
      restoreFramesRef.current -= 1;
      return restoreFramesRef.current > 0;
    });
  }, [restoreNow, shouldFollowRef]);

  const restoreAfterUpdate = useCallback(() => {
    restoreNow(true);
    schedule();
  }, [restoreNow, schedule]);

  useLayoutEffect(() => cancel, [cancel]);

  return useMemo(
    () => ({ cancel, clear, rememberPauseOffset, restoreAfterUpdate, updateFromUserScroll }),
    [cancel, clear, rememberPauseOffset, restoreAfterUpdate, updateFromUserScroll],
  );
};
