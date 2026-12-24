import { useCallback, useLayoutEffect, useRef, useState } from "react";
import type { VListHandle } from "virtua";
import { useLatestRef } from "@/hooks/useLatestRef";
import { SESSION_OPEN_SCROLL_POSITION, USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";
import type { Message } from "@/types/chat";
import type { MessageId } from "@/types/semantic-types.gen";
import { useEditingMessageVisibility } from "./useEditingMessageVisibility";
import { useMessageFollowScheduler } from "./useMessageFollowScheduler";
import {
  BOTTOM_THRESHOLD,
  createSuppressedBoundaryAutoScroll,
  getBoundaryAutoScrollDecision,
  getMessageSessionKey,
  isInitialHistoryHydration,
  type MessageScrollOptions,
  type SuppressedBoundaryAutoScroll,
} from "./useMessageScroll.helpers";
import { usePausedScrollRestore } from "./usePausedScrollRestore";
import { useScrollIntentTracking } from "./useScrollIntentTracking";

export const useMessageScroll = (
  messages: Message[],
  _isLoading: boolean,
  streamingMessageId: MessageId | string | null,
  options: MessageScrollOptions = {},
) => {
  const scrollBoundaryKey = options.scrollBoundaryKey;
  const sessionOpenScrollPosition =
    options.sessionOpenScrollPosition ??
    USER_SETTING_DEFAULTS.settings.chat.session_display.session_open_scroll_position;
  const editingMessageId = options.editingMessageId ?? null;
  const vListRef = useRef<VListHandle>(null);
  const shouldFollowRef = useRef(true);
  const [isAutoScrollPaused, setIsAutoScrollPaused] = useState(false);
  const prevStreamingMessageIdRef = useRef<MessageId | string | null>(null);
  const messagesLengthRef = useLatestRef(messages.length);
  const previousMessagesRef = useRef<Message[]>([]);
  const messageSessionKey = scrollBoundaryKey ?? getMessageSessionKey(messages);
  const prevMessageSessionKeyRef = useRef(messageSessionKey);
  const suppressedBoundaryAutoScrollRef = useRef<SuppressedBoundaryAutoScroll | null>(null);

  const lastObservedScrollOffsetRef = useRef<number | null>(null);
  const pausedScrollRestore = usePausedScrollRestore({ shouldFollowRef, vListRef });
  const { editingTargetRef, editingViewportRef, isEditingMessageVisible, scrollToEditingMessage } =
    useEditingMessageVisibility({ messages, editingMessageId, vListRef });
  const {
    handleUserScrollIntent,
    handleProgrammaticNavigationIntent,
    consumeActiveScrollNotification,
    consumePausedScrollUpdateEvidence,
  } = useScrollIntentTracking(pausedScrollRestore);

  const {
    pendingScrollAfterFollowRestoreRef,
    schedulePendingFollowRetry,
    scheduleInitialScrollToBottom,
    scheduleScrollToBottom,
    scrollToBottom,
    tryPendingFollowScroll,
  } = useMessageFollowScheduler({
    messagesLengthRef,
    shouldFollowRef,
    vListRef,
  });
  const scheduleInitialHistoryPosition = useCallback(() => {
    if (sessionOpenScrollPosition === SESSION_OPEN_SCROLL_POSITION.BOTTOM) {
      scheduleInitialScrollToBottom();
    }
  }, [scheduleInitialScrollToBottom, sessionOpenScrollPosition]);

  const pauseAutoScroll = useCallback(
    (offset?: number) => {
      shouldFollowRef.current = false;
      pausedScrollRestore.rememberPauseOffset(
        offset ?? lastObservedScrollOffsetRef.current ?? vListRef.current?.scrollOffset ?? null,
      );
      setIsAutoScrollPaused(true);
    },
    [pausedScrollRestore],
  );

  const resumeAutoScroll = useCallback(() => {
    pausedScrollRestore.clear();
    shouldFollowRef.current = true;
    setIsAutoScrollPaused(false);
    pendingScrollAfterFollowRestoreRef.current = true;
    if (!tryPendingFollowScroll()) {
      schedulePendingFollowRetry();
    }
  }, [pendingScrollAfterFollowRestoreRef, pausedScrollRestore, schedulePendingFollowRetry, tryPendingFollowScroll]);

  const updatePausedScrollFromUserIntent = useCallback(
    (offset: number) => {
      if (!consumePausedScrollUpdateEvidence()) return;
      pausedScrollRestore.updateFromUserScroll(offset);
    },
    [consumePausedScrollUpdateEvidence, pausedScrollRestore],
  );

  // Called by VList's onScroll. Pauses auto-scroll when the user scrolls away
  // from the bottom, regardless of whether a stream is active. Input handlers
  // only provide evidence; the VList notification supplies direction and the
  // actual offset transition.
  const handleScroll = useCallback(
    (offset: number) => {
      const el = vListRef.current;
      const isMeasuredScrollable =
        el !== null &&
        Number.isFinite(offset) &&
        Number.isFinite(el.scrollSize) &&
        Number.isFinite(el.viewportSize) &&
        el.viewportSize > 0 &&
        el.scrollSize > el.viewportSize;
      if (!isMeasuredScrollable) {
        lastObservedScrollOffsetRef.current = null;
        return;
      }

      const previousOffset = lastObservedScrollOffsetRef.current;
      lastObservedScrollOffsetRef.current = offset;
      if (!shouldFollowRef.current) {
        updatePausedScrollFromUserIntent(offset);
        return;
      }
      if (!consumeActiveScrollNotification()) return;
      if (previousOffset === null) return;
      if (offset >= previousOffset) return;

      const distanceFromBottom = el.scrollSize - offset - el.viewportSize;
      if (distanceFromBottom > BOTTOM_THRESHOLD) {
        pauseAutoScroll(offset);
      }
    },
    [consumeActiveScrollNotification, pauseAutoScroll, updatePausedScrollFromUserIntent],
  );

  useLayoutEffect(() => {
    const prevSessionKey = prevMessageSessionKeyRef.current;
    if (prevSessionKey === messageSessionKey) return;

    const wasPaused = !shouldFollowRef.current;
    prevMessageSessionKeyRef.current = messageSessionKey;
    lastObservedScrollOffsetRef.current = null;
    pausedScrollRestore.clear();
    shouldFollowRef.current = true;
    setIsAutoScrollPaused(false);
    suppressedBoundaryAutoScrollRef.current = createSuppressedBoundaryAutoScroll(
      previousMessagesRef.current,
      prevSessionKey,
      messageSessionKey,
    );

    if (wasPaused) {
      pendingScrollAfterFollowRestoreRef.current = true;
      if (!tryPendingFollowScroll()) {
        schedulePendingFollowRetry();
      }
    }
  }, [
    messageSessionKey,
    pendingScrollAfterFollowRestoreRef,
    pausedScrollRestore,
    schedulePendingFollowRetry,
    tryPendingFollowScroll,
  ]);

  const preservePausedScrollPosition = useCallback(() => {
    pausedScrollRestore.restoreAfterUpdate();
  }, [pausedScrollRestore]);

  const handleMessageUpdateScroll = useCallback(() => {
    if (messages.length === 0) return;
    if (!shouldFollowRef.current) {
      preservePausedScrollPosition();
      return;
    }
    scheduleScrollToBottom();
  }, [messages.length, preservePausedScrollPosition, scheduleScrollToBottom]);

  // New generation (streamingMessageId: null → value): always reset shouldFollow and scroll.
  // Generation completion (value → null): retry follow while still following so final
  // Markdown/rendering size changes settle at the bottom without a resize observer bridge.
  useLayoutEffect(() => {
    const prevStreamingId = prevStreamingMessageIdRef.current;
    prevStreamingMessageIdRef.current = streamingMessageId;

    if (prevStreamingId === null && streamingMessageId !== null) {
      pausedScrollRestore.clear();
      shouldFollowRef.current = true;
      setIsAutoScrollPaused(false);
      suppressedBoundaryAutoScrollRef.current = null;
      pendingScrollAfterFollowRestoreRef.current = true;
      scheduleScrollToBottom();
      schedulePendingFollowRetry();
    }

    if (prevStreamingId !== null && streamingMessageId === null && shouldFollowRef.current) {
      pendingScrollAfterFollowRestoreRef.current = true;
      scheduleScrollToBottom();
      schedulePendingFollowRetry();
    }
  }, [
    streamingMessageId,
    pendingScrollAfterFollowRestoreRef,
    pausedScrollRestore,
    schedulePendingFollowRetry,
    scheduleScrollToBottom,
  ]);

  // Scroll to bottom when messages change, if shouldFollow is true.
  useLayoutEffect(() => {
    const previousMessages = previousMessagesRef.current;
    previousMessagesRef.current = messages;
    const isHistoryHydration = isInitialHistoryHydration(previousMessages.length, messages);

    const suppressedBoundary = suppressedBoundaryAutoScrollRef.current;
    const boundaryDecision = suppressedBoundary
      ? getBoundaryAutoScrollDecision(suppressedBoundary, messageSessionKey, messages)
      : null;
    if (boundaryDecision === "hold") return;
    if (boundaryDecision !== null) {
      suppressedBoundaryAutoScrollRef.current = null;
    }
    if (boundaryDecision === "preserve") {
      if (!shouldFollowRef.current) pausedScrollRestore.restoreAfterUpdate();
      return;
    }
    if (boundaryDecision === "suppress" || isHistoryHydration) {
      scheduleInitialHistoryPosition();
      return;
    }

    handleMessageUpdateScroll();
  }, [messages, messageSessionKey, handleMessageUpdateScroll, pausedScrollRestore, scheduleInitialHistoryPosition]);

  // Intentionally runs after every render so pending follow restore can observe
  // VList remounts where vListRef.current becomes available after state updates.
  useLayoutEffect(() => {
    if (isAutoScrollPaused || !pendingScrollAfterFollowRestoreRef.current) return;
    if (tryPendingFollowScroll()) return;
    schedulePendingFollowRetry();
  });

  return {
    vListRef,
    scrollToBottom,
    isAutoScrollPaused,
    pauseAutoScroll,
    resumeAutoScroll,
    handleScroll,
    handleUserScrollIntent,
    handleProgrammaticNavigationIntent,
    editingTargetRef,
    editingViewportRef,
    isEditingMessageVisible,
    scrollToEditingMessage,
  };
};
