import { type RefObject, useInsertionEffect, useRef } from "react";

/**
 * A ref that follows the value of the latest committed render, for code that runs after render:
 * effects, event handlers, and async callbacks. It must not be read during render.
 *
 * The copy happens in an insertion effect so that layout effects of children, which run before the
 * parent's layout effects, already see the new value.
 * Ref callbacks that detach a child run even earlier in the commit and still see the previous value.
 */
export const useLatestRef = <T>(value: T): RefObject<T> => {
  const ref = useRef(value);
  useInsertionEffect(() => {
    ref.current = value;
  });
  return ref;
};
