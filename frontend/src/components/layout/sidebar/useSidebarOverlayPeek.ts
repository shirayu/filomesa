import { type PointerEvent, useCallback, useEffect, useRef } from "react";

interface SidebarOverlayPeekState {
  openSources: Set<string>;
  leaveSuppressed: boolean;
}

export const useSidebarOverlayPeek = (isPinned: boolean, isPeekOpen: boolean, setPeekOpen: (open: boolean) => void) => {
  const stateRef = useRef<SidebarOverlayPeekState>({ openSources: new Set(), leaveSuppressed: false });
  const previousPanelStateRef = useRef({ isPinned, isPeekOpen });

  const handleOverlayOpenChange = useCallback(
    (overlayKey: string, open: boolean) => {
      const state = stateRef.current;
      if (open) {
        state.openSources.add(overlayKey);
        return;
      }
      state.openSources.delete(overlayKey);
      if (state.openSources.size === 0 && state.leaveSuppressed) {
        state.leaveSuppressed = false;
        if (!isPinned) setPeekOpen(false);
      }
    },
    [isPinned, setPeekOpen],
  );

  useEffect(() => {
    const previous = previousPanelStateRef.current;
    if (previous.isPinned !== isPinned || previous.isPeekOpen !== isPeekOpen) {
      stateRef.current.openSources.clear();
      stateRef.current.leaveSuppressed = false;
      previousPanelStateRef.current = { isPinned, isPeekOpen };
    }
  }, [isPinned, isPeekOpen]);

  const handlePeekEnter = () => {
    stateRef.current.leaveSuppressed = false;
    if (!isPinned) setPeekOpen(true);
  };

  const handlePeekLeave = () => {
    if (isPinned) return;
    if (stateRef.current.openSources.size > 0) {
      stateRef.current.leaveSuppressed = true;
      return;
    }
    setPeekOpen(false);
  };

  const handlePanelPointerEnter = (event: PointerEvent<HTMLElement>) => {
    if (event.currentTarget.contains(event.target as Node)) {
      stateRef.current.leaveSuppressed = false;
    }
  };

  return { handleOverlayOpenChange, handlePeekEnter, handlePeekLeave, handlePanelPointerEnter };
};
