import { type RefObject, useInsertionEffect, useRef } from "react";

/**
 * Raises `justFinishedRef` when a load completes. Recorded at commit, so a discarded render cannot
 * report a completion; an insertion effect runs before every effect that reads the flag.
 */
export const useLoadingCompletionLatch = (isLoading: boolean, justFinishedRef: RefObject<boolean>): void => {
  const previousIsLoadingRef = useRef(isLoading);
  useInsertionEffect(() => {
    if (previousIsLoadingRef.current && !isLoading) {
      justFinishedRef.current = true;
    }
    previousIsLoadingRef.current = isLoading;
  }, [isLoading, justFinishedRef]);
};
