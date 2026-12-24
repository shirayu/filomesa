import { useCallback, useEffect, useRef, useSyncExternalStore } from "react";

export interface UseMediaQueryOptions {
  defaultValue?: boolean;
  onChange?: (matches: boolean) => void;
}

export const getMediaQueryMatches = (query: string, defaultValue = false): boolean => {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") {
    return defaultValue;
  }
  return window.matchMedia(query).matches;
};

export const useMediaQuery = (query: string, options: UseMediaQueryOptions = {}): boolean => {
  const { defaultValue = false, onChange } = options;
  const onChangeRef = useRef(onChange);

  useEffect(() => {
    onChangeRef.current = onChange;
  }, [onChange]);

  const subscribe = useCallback(
    (onStoreChange: () => void) => {
      if (typeof window === "undefined" || typeof window.matchMedia !== "function") return () => undefined;

      const mediaQuery = window.matchMedia(query);
      if (typeof mediaQuery.addEventListener !== "function" || typeof mediaQuery.removeEventListener !== "function") {
        return () => undefined;
      }

      const handleChange = (event: MediaQueryListEvent) => {
        onStoreChange();
        onChangeRef.current?.(event.matches);
      };
      mediaQuery.addEventListener("change", handleChange);
      return () => mediaQuery.removeEventListener("change", handleChange);
    },
    [query],
  );
  const getSnapshot = () => getMediaQueryMatches(query, defaultValue);

  return useSyncExternalStore(subscribe, getSnapshot, () => defaultValue);
};
