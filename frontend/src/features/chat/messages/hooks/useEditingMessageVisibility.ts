import { type RefObject, useCallback, useEffect, useRef, useState } from "react";
import type { VListHandle } from "virtua";
import { useAdjustStateOnChange } from "@/hooks/useAdjustStateOnChange";
import { useLatestRef } from "@/hooks/useLatestRef";
import type { Message } from "@/types/chat";
import type { MessageId } from "@/types/semantic-types.gen";

type UseEditingMessageVisibilityOptions = {
  messages: Message[];
  editingMessageId: MessageId | null;
  vListRef: RefObject<VListHandle | null>;
};

const hasPositiveArea = (rect: DOMRectReadOnly): boolean => rect.width > 0 && rect.height > 0;

/**
 * Tracks whether the inline editor's real DOM target intersects the message
 * list viewport with positive area, and owns the two-stage jump back to it.
 * Scoped to a single active editor; does not touch shouldFollowRef,
 * isAutoScrollPaused, or paused offset memory.
 */
export const useEditingMessageVisibility = ({
  messages,
  editingMessageId,
  vListRef,
}: UseEditingMessageVisibilityOptions) => {
  // Keyed by message: a ref detach from the previous editor cannot describe the next one.
  const [visibility, setVisibility] = useState<{ messageId: MessageId | null; isVisible: boolean }>({
    messageId: editingMessageId,
    isVisible: true,
  });
  const isEditingMessageVisible = visibility.messageId === editingMessageId ? visibility.isVisible : true;
  useAdjustStateOnChange(editingMessageId, () => setVisibility({ messageId: editingMessageId, isVisible: true }));
  const targetNodeRef = useRef<HTMLElement | null>(null);
  const rootNodeRef = useRef<HTMLElement | null>(null);
  const observerRef = useRef<IntersectionObserver | null>(null);
  const pendingJumpRef = useRef(false);
  const editingMessageIdRef = useLatestRef<MessageId | null>(editingMessageId);
  const messagesRef = useLatestRef<Message[]>(messages);

  const disconnectObserver = useCallback(() => {
    observerRef.current?.disconnect();
    observerRef.current = null;
  }, []);

  const connectObserver = useCallback(() => {
    disconnectObserver();
    const target = targetNodeRef.current;
    const root = rootNodeRef.current;
    const messageId = editingMessageIdRef.current;
    if (!target || !root || messageId === null) return;

    const observer = new IntersectionObserver(
      (entries) => {
        const entry = entries[entries.length - 1];
        if (!entry) return;
        setVisibility({ messageId, isVisible: entry.isIntersecting && hasPositiveArea(entry.intersectionRect) });
      },
      { root },
    );
    observer.observe(target);
    observerRef.current = observer;
  }, [disconnectObserver, editingMessageIdRef]);

  const alignTargetToViewport = useCallback(() => {
    const target = targetNodeRef.current;
    const root = rootNodeRef.current;
    const list = vListRef.current;
    if (!target || !root || !list) return;

    const targetRect = target.getBoundingClientRect();
    const rootRect = root.getBoundingClientRect();
    const targetCenter = targetRect.top + targetRect.height / 2;
    const rootCenter = rootRect.top + rootRect.height / 2;
    const delta = targetCenter - rootCenter;
    if (delta === 0) return;
    list.scrollBy(delta);
  }, [vListRef]);

  const editingTargetRef = useCallback(
    (node: HTMLElement | null) => {
      targetNodeRef.current = node;

      if (node === null) {
        disconnectObserver();
        const messageId = editingMessageIdRef.current;
        if (messageId !== null) setVisibility({ messageId, isVisible: false });
        return;
      }

      connectObserver();
      if (pendingJumpRef.current) {
        pendingJumpRef.current = false;
        alignTargetToViewport();
      }
    },
    [alignTargetToViewport, connectObserver, disconnectObserver, editingMessageIdRef],
  );

  const editingViewportRef = useCallback(
    (node: HTMLElement | null) => {
      rootNodeRef.current = node;

      if (node === null) {
        disconnectObserver();
        const messageId = editingMessageIdRef.current;
        if (messageId !== null) setVisibility({ messageId, isVisible: false });
        return;
      }

      connectObserver();
    },
    [connectObserver, disconnectObserver, editingMessageIdRef],
  );

  const scrollToEditingMessage = useCallback(() => {
    const messageId = editingMessageIdRef.current;
    if (messageId === null) return;

    if (targetNodeRef.current) {
      alignTargetToViewport();
      return;
    }

    const list = vListRef.current;
    const index = messagesRef.current.findIndex((message) => message.id === messageId);
    if (index === -1 || !list) return;

    pendingJumpRef.current = true;
    list.scrollToIndex(index, { align: "center" });
  }, [alignTargetToViewport, vListRef, editingMessageIdRef, messagesRef]);

  useEffect(() => {
    if (editingMessageId === null) {
      pendingJumpRef.current = false;
      disconnectObserver();
      return;
    }

    connectObserver();

    return () => {
      pendingJumpRef.current = false;
      disconnectObserver();
    };
  }, [editingMessageId, connectObserver, disconnectObserver]);

  return {
    editingTargetRef,
    editingViewportRef,
    isEditingMessageVisible,
    scrollToEditingMessage,
  };
};
