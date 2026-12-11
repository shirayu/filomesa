import { useCallback, useEffect } from "react";
import type { VListHandle } from "virtua";
import type { Message } from "@/types/chat";
import type { MessageListRelativeNavigation } from "./MessageList.types";
import { useMessageNavigationCursor } from "./useMessageNavigationCursor";

type UseMessageListRelativeNavigationOptions = {
  messages: Message[];
  vListRef: React.RefObject<VListHandle | null>;
  remountKey: string;
  onProgrammaticNavigationIntent: () => void;
  onRelativeNavigationReady?: (navigation: MessageListRelativeNavigation) => void;
};

/**
 * Wires the identity-aware navigation cursor to an actual scrollToIndex call and
 * registers the resulting jump handlers with the page facade, mirroring the
 * onScrollReady registration pattern.
 */
export const useMessageListRelativeNavigation = ({
  messages,
  vListRef,
  remountKey,
  onProgrammaticNavigationIntent,
  onRelativeNavigationReady,
}: UseMessageListRelativeNavigationOptions) => {
  const handleNavigateToIndex = useCallback(
    (targetIndex: number) => {
      onProgrammaticNavigationIntent();
      vListRef.current?.scrollToIndex(targetIndex, { align: "center" });
    },
    [onProgrammaticNavigationIntent, vListRef],
  );

  const { jumpToPreviousMessage, jumpToNextMessage, resetCursor } = useMessageNavigationCursor({
    messages,
    vListRef,
    remountKey,
    onNavigate: handleNavigateToIndex,
  });

  useEffect(() => {
    if (onRelativeNavigationReady) {
      onRelativeNavigationReady({ jumpToPreviousMessage, jumpToNextMessage });
    }
  }, [onRelativeNavigationReady, jumpToPreviousMessage, jumpToNextMessage]);

  return { resetCursor };
};
