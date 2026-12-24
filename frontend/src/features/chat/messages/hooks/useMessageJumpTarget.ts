import { useCallback, useEffect, useRef, useState } from "react";
import type { VListHandle } from "virtua";
import { useLatestRef } from "@/hooks/useLatestRef";
import type { Message } from "@/types/chat";
import { type MessageId, trustedDurationMilliseconds } from "@/types/semantic-types.gen";

const HIGHLIGHT_DURATION_MS = trustedDurationMilliseconds(2000);
// Messages can still be loading (API in flight) when the jump target arrives, so we
// keep retrying on every message-list update rather than giving up after a few frames.
const JUMP_TARGET_TIMEOUT_MS = trustedDurationMilliseconds(10_000);

export const useMessageJumpTarget = (
  messages: Message[],
  vListRef: React.RefObject<Pick<VListHandle, "scrollToIndex"> | null>,
  jumpToMessageId: MessageId | string | null,
  onJumped: () => void,
) => {
  const [highlightedMessageId, setHighlightedMessageId] = useState<MessageId | string | null>(null);
  const pendingTargetIdRef = useRef<MessageId | string | null>(null);
  const pendingDeadlineRef = useRef(0);
  const retryRafIdRef = useRef<number>(0);
  const highlightTimeoutRef = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const onJumpedRef = useLatestRef(onJumped);

  const cancelRetry = useCallback(() => {
    if (retryRafIdRef.current !== 0) {
      cancelAnimationFrame(retryRafIdRef.current);
      retryRafIdRef.current = 0;
    }
  }, []);

  const giveUp = useCallback(() => {
    pendingTargetIdRef.current = null;
    cancelRetry();
    onJumpedRef.current();
  }, [cancelRetry, onJumpedRef]);

  useEffect(() => {
    return () => {
      cancelRetry();
      clearTimeout(highlightTimeoutRef.current);
    };
  }, [cancelRetry]);

  // biome-ignore lint/correctness/useExhaustiveDependencies: tryScroll reads the latest messages/vListRef via closure; re-running on their identity change is the intended retry trigger
  useEffect(() => {
    if (!jumpToMessageId) return;

    if (pendingTargetIdRef.current !== jumpToMessageId) {
      pendingTargetIdRef.current = jumpToMessageId;
      pendingDeadlineRef.current = Date.now() + JUMP_TARGET_TIMEOUT_MS;
    }

    const tryScroll = () => {
      if (pendingTargetIdRef.current !== jumpToMessageId) return;

      const index = messages.findIndex((message) => message.id === jumpToMessageId);
      const list = vListRef.current;
      if (index === -1 || !list) {
        if (Date.now() >= pendingDeadlineRef.current) {
          giveUp();
        } else {
          retryRafIdRef.current = requestAnimationFrame(tryScroll);
        }
        return;
      }

      list.scrollToIndex(index, { align: "center" });
      setHighlightedMessageId(jumpToMessageId);
      clearTimeout(highlightTimeoutRef.current);
      // lint: timer-lifecycle-exempt - cleared by the unmount effect (clearTimeout of highlightTimeoutRef)
      highlightTimeoutRef.current = setTimeout(() => {
        setHighlightedMessageId(null);
      }, HIGHLIGHT_DURATION_MS);
      pendingTargetIdRef.current = null;
      cancelRetry();
      onJumpedRef.current();
    };

    cancelRetry();
    retryRafIdRef.current = requestAnimationFrame(tryScroll);

    return cancelRetry;
  }, [jumpToMessageId, messages, giveUp, cancelRetry]);

  return { highlightedMessageId };
};
