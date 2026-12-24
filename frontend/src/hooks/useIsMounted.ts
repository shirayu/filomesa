import { useCallback, useEffect, useRef } from "react";

/** Returns a stable function telling callbacks whether the component is still mounted. */
export const useIsMounted = (): (() => boolean) => {
  const mountedRef = useRef(true);
  useEffect(() => {
    // Set on every mount so that the StrictMode unmount/remount probe does not leave it false.
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);
  return useCallback(() => mountedRef.current, []);
};
