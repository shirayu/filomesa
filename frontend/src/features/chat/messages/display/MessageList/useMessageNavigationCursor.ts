import { useCallback, useEffect, useRef } from "react";
import type { VListHandle } from "virtua";
import type { Message } from "@/types/chat";

type NavigationDirection = "previous" | "next";

type NavigationCursorVListHandle = Pick<VListHandle, "scrollOffset" | "viewportSize" | "findItemIndex">;

type UseMessageNavigationCursorOptions = {
  messages: Message[];
  vListRef: React.RefObject<NavigationCursorVListHandle | null>;
  remountKey: string;
  onNavigate: (targetIndex: number) => void;
};

/**
 * Owns the identity-aware cursor used by relative message navigation (prev/next
 * keyboard jumps). The first jump anchors near the viewport center; repeated jumps
 * move the cursor +/-1 without re-deriving position from scroll geometry, since a
 * variable item height and end-of-list scroll clamp can otherwise make the viewport's
 * leading item index repeat on successive presses. The cursor resets on a remount
 * boundary change (session/branch switch) or when the message it currently points at
 * no longer exists, but survives plain streaming/append updates that keep that
 * message's identity in place.
 */
export const useMessageNavigationCursor = ({
  messages,
  vListRef,
  remountKey,
  onNavigate,
}: UseMessageNavigationCursorOptions) => {
  const cursorIndexRef = useRef<number | null>(null);
  const cursorMessageIdRef = useRef<Message["id"] | null>(null);
  const remountKeyRef = useRef(remountKey);

  const resetCursor = useCallback(() => {
    cursorIndexRef.current = null;
    cursorMessageIdRef.current = null;
  }, []);

  useEffect(() => {
    if (remountKeyRef.current === remountKey) return;
    remountKeyRef.current = remountKey;
    resetCursor();
  }, [remountKey, resetCursor]);

  useEffect(() => {
    const cursorMessageId = cursorMessageIdRef.current;
    if (cursorMessageId === null) return;
    const stillPresent = messages.some((message) => message.id === cursorMessageId);
    if (!stillPresent) {
      resetCursor();
    }
  }, [messages, resetCursor]);

  const anchorFromViewport = useCallback((): number | null => {
    const list = vListRef.current;
    if (!list || messages.length === 0) return null;
    if (!Number.isFinite(list.scrollOffset) || !Number.isFinite(list.viewportSize) || list.viewportSize <= 0) {
      return 0;
    }
    const centerOffset = list.scrollOffset + list.viewportSize / 2;
    const index = list.findItemIndex(centerOffset);
    return Math.min(Math.max(index, 0), messages.length - 1);
  }, [messages.length, vListRef]);

  const navigate = useCallback(
    (direction: NavigationDirection) => {
      if (messages.length === 0) return;

      const currentIndex = cursorIndexRef.current;
      if (currentIndex === null) {
        const anchorIndex = anchorFromViewport();
        if (anchorIndex === null) return;
        cursorIndexRef.current = anchorIndex;
        cursorMessageIdRef.current = messages[anchorIndex]?.id ?? null;
        onNavigate(anchorIndex);
        return;
      }

      const delta = direction === "previous" ? -1 : 1;
      const targetIndex = currentIndex + delta;

      // At an edge: keep the cursor where it is (no-op), do not scroll further.
      if (targetIndex < 0 || targetIndex > messages.length - 1) return;

      cursorIndexRef.current = targetIndex;
      cursorMessageIdRef.current = messages[targetIndex]?.id ?? null;
      onNavigate(targetIndex);
    },
    [anchorFromViewport, messages, onNavigate],
  );

  const jumpToPreviousMessage = useCallback(() => navigate("previous"), [navigate]);
  const jumpToNextMessage = useCallback(() => navigate("next"), [navigate]);

  return { jumpToPreviousMessage, jumpToNextMessage, resetCursor };
};
