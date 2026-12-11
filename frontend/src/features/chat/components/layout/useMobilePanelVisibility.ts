import { useCallback, useEffect, useState } from "react";
import { MEDIA_QUERIES } from "@/constants/breakpoints";
import { useMediaQuery } from "@/hooks/useMediaQuery";

/**
 * Shared visibility for the mobile header panel that holds both the model
 * selector and the title editor. Only meaningful on mobile: desktop renders
 * both sections unconditionally and ignores this flag.
 */
export function useMobilePanelVisibility() {
  const isDesktopViewport = useMediaQuery(MEDIA_QUERIES.md);
  const [isVisible, setIsVisible] = useState(false);

  // biome-ignore lint/correctness/useExhaustiveDependencies: isDesktopViewport is the reset trigger, not a value read in the body
  useEffect(() => {
    setIsVisible(false);
  }, [isDesktopViewport]);

  const show = useCallback(() => setIsVisible(true), []);
  const hide = useCallback(() => setIsVisible(false), []);
  const toggle = useCallback(() => setIsVisible((visible) => !visible), []);

  return { isDesktopViewport, isVisible, show, hide, toggle };
}
