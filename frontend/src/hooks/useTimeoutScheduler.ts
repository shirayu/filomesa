import { useCallback, useEffect, useMemo, useRef } from "react";

export interface TimeoutScheduler {
  /** Runs `callback` after `delayMs`, replacing any callback that is still pending. */
  schedule: (callback: () => void, delayMs: number) => void;
  /** Drops the pending callback, if any. */
  cancel: () => void;
}

/**
 * Owns one pending timeout for a component or hook. The pending callback is
 * dropped on unmount and later `schedule` calls are ignored, so it can never run
 * after the owner is gone. Prefer this
 * over a raw `setTimeout` in event handlers; the timer-lifecycle lint enforces it.
 *
 * The scheduler holds a single pending callback: scheduling again replaces it.
 * Independent timers in one component each need their own scheduler instance.
 */
export function useTimeoutScheduler(): TimeoutScheduler {
  const handleRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const mountedRef = useRef(false);

  const cancel = useCallback(() => {
    if (handleRef.current === null) return;
    clearTimeout(handleRef.current);
    handleRef.current = null;
  }, []);

  const schedule = useCallback(
    (callback: () => void, delayMs: number) => {
      cancel();
      // Async handlers (e.g. copy after `await`) can reach here after unmount.
      if (!mountedRef.current) return;
      // lint: timer-lifecycle-exempt - this hook is the owner that clears the timer on unmount
      handleRef.current = setTimeout(() => {
        handleRef.current = null;
        callback();
      }, delayMs);
    },
    [cancel],
  );

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      cancel();
    };
  }, [cancel]);

  return useMemo(() => ({ schedule, cancel }), [schedule, cancel]);
}
