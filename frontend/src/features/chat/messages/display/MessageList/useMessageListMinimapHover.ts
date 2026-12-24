import { type PointerEvent, type RefObject, useCallback, useEffect, useRef } from "react";
import { useAdjustStateOnChange } from "@/hooks/useAdjustStateOnChange";

const OVERLAY_SCROLLBAR_HOVER_WIDTH_PX = 16;

type UseMessageListMinimapHoverParams = {
  isDesktop: boolean;
  minimapRef: RefObject<HTMLDivElement | null>;
  setOpen: (open: boolean) => void;
  setPointerAlignOffset: (offset: number) => void;
  clearCloseTimeout: () => void;
  scheduleClose: () => void;
  scrollbarInsideRef: { current: boolean };
  contentInsideRef: { current: boolean };
  pointerInteractionRef: { current: boolean };
};

/** Keeps scrollbar hover detection pointer-transparent while preserving Popover hover behavior. */
export const useMessageListMinimapHover = ({
  isDesktop,
  minimapRef,
  setOpen,
  setPointerAlignOffset,
  clearCloseTimeout,
  scheduleClose,
  scrollbarInsideRef,
  contentInsideRef,
  pointerInteractionRef,
}: UseMessageListMinimapHoverParams) => {
  const lastPointerPositionRef = useRef<{ clientX: number; clientY: number } | null>(null);

  const getScrollOwner = useCallback((): HTMLElement | null => {
    const viewport = minimapRef.current?.parentElement;
    if (!viewport) return null;
    return viewport.querySelector<HTMLElement>("[data-scroll-owner='message-list']") ?? viewport;
  }, [minimapRef]);

  const isOverScrollbar = useCallback(
    (clientX: number, clientY: number) => {
      const scrollOwner = getScrollOwner();
      if (!scrollOwner) return false;
      const rect = scrollOwner.getBoundingClientRect();
      const scrollbarWidth = Math.max(
        scrollOwner.offsetWidth - scrollOwner.clientWidth,
        OVERLAY_SCROLLBAR_HOVER_WIDTH_PX,
      );
      return (
        clientX >= rect.right - scrollbarWidth && clientX <= rect.right && clientY >= rect.top && clientY <= rect.bottom
      );
    },
    [getScrollOwner],
  );

  const updateScrollbarHover = useCallback(
    (clientX: number, clientY: number) => {
      if (isOverScrollbar(clientX, clientY)) {
        if (!scrollbarInsideRef.current) {
          const minimapRect = minimapRef.current?.getBoundingClientRect();
          setPointerAlignOffset(minimapRect ? clientY - minimapRect.top : 0);
        }
        scrollbarInsideRef.current = true;
        pointerInteractionRef.current = true;
        clearCloseTimeout();
        setOpen(true);
        return;
      }

      if (!scrollbarInsideRef.current) return;
      scrollbarInsideRef.current = false;
      scheduleClose();
    },
    [
      clearCloseTimeout,
      isOverScrollbar,
      minimapRef,
      pointerInteractionRef,
      scheduleClose,
      scrollbarInsideRef,
      setOpen,
      setPointerAlignOffset,
    ],
  );

  useEffect(() => {
    if (!isDesktop) return;

    const handlePointerMove = (event: globalThis.PointerEvent) => {
      lastPointerPositionRef.current = { clientX: event.clientX, clientY: event.clientY };
      updateScrollbarHover(event.clientX, event.clientY);
    };
    const handlePointerOut = (event: globalThis.PointerEvent) => {
      if (event.relatedTarget !== null) return;
      scrollbarInsideRef.current = false;
      scheduleClose();
    };
    const handleResize = () => {
      const lastPointer = lastPointerPositionRef.current;
      if (lastPointer) updateScrollbarHover(lastPointer.clientX, lastPointer.clientY);
    };

    window.addEventListener("pointermove", handlePointerMove);
    window.addEventListener("pointerout", handlePointerOut);
    window.addEventListener("resize", handleResize);
    const visualViewport = window.visualViewport;
    visualViewport?.addEventListener("resize", handleResize);

    let resizeObserver: ResizeObserver | undefined;
    if (typeof ResizeObserver !== "undefined") {
      resizeObserver = new ResizeObserver(handleResize);
      const scrollOwner = getScrollOwner();
      if (scrollOwner) resizeObserver.observe(scrollOwner);
    }

    return () => {
      window.removeEventListener("pointermove", handlePointerMove);
      window.removeEventListener("pointerout", handlePointerOut);
      window.removeEventListener("resize", handleResize);
      visualViewport?.removeEventListener("resize", handleResize);
      resizeObserver?.disconnect();
    };
  }, [getScrollOwner, isDesktop, scheduleClose, scrollbarInsideRef, updateScrollbarHover]);

  // setOpen is the owning component's own state setter.
  useAdjustStateOnChange(isDesktop, () => {
    if (!isDesktop) setOpen(false);
  });
  useEffect(() => {
    if (isDesktop) return;
    clearCloseTimeout();
    scrollbarInsideRef.current = false;
    contentInsideRef.current = false;
    pointerInteractionRef.current = false;
  }, [clearCloseTimeout, contentInsideRef, isDesktop, pointerInteractionRef, scrollbarInsideRef]);

  const openPopover = useCallback(() => {
    const minimapRect = minimapRef.current?.getBoundingClientRect();
    setPointerAlignOffset(minimapRect ? minimapRect.height / 2 : 0);
    setOpen(true);
  }, [minimapRef, setOpen, setPointerAlignOffset]);

  const handleContentPointerEnter = useCallback(
    (_event: PointerEvent<HTMLElement>) => {
      contentInsideRef.current = true;
      pointerInteractionRef.current = true;
      clearCloseTimeout();
      setOpen(true);
    },
    [clearCloseTimeout, contentInsideRef, pointerInteractionRef, setOpen],
  );

  const handleContentPointerLeave = useCallback(
    (_event: PointerEvent<HTMLElement>) => {
      contentInsideRef.current = false;
      scheduleClose();
    },
    [contentInsideRef, scheduleClose],
  );

  return {
    handleContentPointerEnter,
    handleContentPointerLeave,
    isOverScrollbar,
    openPopover,
  };
};
