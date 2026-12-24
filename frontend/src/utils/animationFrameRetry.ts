import type { RefObject } from "react";

/**
 * Runs `attempt` on the next animation frame and again on each following frame while it returns true.
 * `frameIdRef` holds the pending frame for cancellation and is reset to `idleFrameId` while `attempt`
 * runs. It lives outside components because a self-rescheduling closure cannot be memoized there.
 */
export const retryEachFrame = <Idle extends number | null>(
  frameIdRef: RefObject<number | Idle>,
  idleFrameId: Idle,
  attempt: () => boolean,
): void => {
  const tick = () => {
    frameIdRef.current = idleFrameId;
    if (attempt()) frameIdRef.current = requestAnimationFrame(tick);
  };
  frameIdRef.current = requestAnimationFrame(tick);
};
