import { type RefObject, useRef } from "react";

/** The caller's ref when one is provided, otherwise one owned by the calling component. */
export const useFallbackRef = <T>(providedRef: RefObject<T> | undefined, initialValue: T): RefObject<T> => {
  const localRef = useRef<T>(initialValue);
  return providedRef ?? localRef;
};
