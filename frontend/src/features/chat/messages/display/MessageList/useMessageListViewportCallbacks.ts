import { useCallback } from "react";

type UseMessageListViewportCallbacksOptions = {
  onJumpToMessageHandled?: () => void;
  pauseAutoScroll: () => void;
  resumeAutoScroll: () => void;
  scrollToEditingMessage: () => void;
};

/**
 * Wraps a handful of MessageList's simple pass-through callbacks (jump-handled,
 * pause/resume auto-scroll, scroll-to-editor) so MessageList itself stays under
 * the file line-count budget without changing their behavior.
 */
export const useMessageListViewportCallbacks = ({
  onJumpToMessageHandled,
  pauseAutoScroll,
  resumeAutoScroll,
  scrollToEditingMessage,
}: UseMessageListViewportCallbacksOptions) => {
  const handleJumpHandled = useCallback(() => {
    onJumpToMessageHandled?.();
  }, [onJumpToMessageHandled]);
  const handlePauseAutoScroll = useCallback(() => {
    pauseAutoScroll();
  }, [pauseAutoScroll]);
  const handleResumeAutoScroll = useCallback(() => {
    resumeAutoScroll();
  }, [resumeAutoScroll]);
  const handleScrollToEditor = useCallback(() => {
    scrollToEditingMessage();
  }, [scrollToEditingMessage]);

  return { handleJumpHandled, handlePauseAutoScroll, handleResumeAutoScroll, handleScrollToEditor };
};
