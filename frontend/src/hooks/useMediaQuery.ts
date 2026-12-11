import { useEffect, useRef, useState } from "react";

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
  const [matches, setMatches] = useState(() => getMediaQueryMatches(query, defaultValue));
  const onChangeRef = useRef(onChange);

  useEffect(() => {
    onChangeRef.current = onChange;
  }, [onChange]);

  useEffect(() => {
    if (typeof window === "undefined" || typeof window.matchMedia !== "function") {
      return;
    }

    const mediaQuery = window.matchMedia(query);
    const handleChange = (event: MediaQueryListEvent) => {
      setMatches(event.matches);
      onChangeRef.current?.(event.matches);
    };

    setMatches(mediaQuery.matches);

    if (typeof mediaQuery.addEventListener !== "function" || typeof mediaQuery.removeEventListener !== "function") {
      return;
    }

    mediaQuery.addEventListener("change", handleChange);
    return () => mediaQuery.removeEventListener("change", handleChange);
  }, [query]);

  return matches;
};
