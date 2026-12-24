import { useState } from "react";

/**
 * Adjusts the calling component's state during the render in which `value` first differs from the
 * previous one, so that no frame is committed with stale state and no effect is needed.
 *
 * `adjust` may only call state setters of the calling component. `value` must keep its identity
 * while unchanged: an object rebuilt on every render loops until React aborts the render.
 */
export const useAdjustStateOnChange = <T>(value: T, adjust: (previous: T) => void): void => {
  const [previous, setPrevious] = useState(() => value);
  if (!Object.is(previous, value)) {
    setPrevious(() => value);
    adjust(previous);
  }
};
