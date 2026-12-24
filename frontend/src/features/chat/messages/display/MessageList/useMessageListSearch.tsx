import { useCallback, useEffect } from "react";
import type { VListHandle } from "virtua";
import { useOptionalGlobalSearch } from "@/hooks/useGlobalSearch";
import type { Message } from "@/types/chat";
import type { MessageId } from "@/types/semantic-types.gen";
import { MessageSearchBar } from "./MessageSearchBar";
import { useMessageSearch } from "./useMessageSearch";

type UseMessageListSearchOptions = {
  messages: Message[];
  vListRef: React.RefObject<VListHandle | null>;
  onProgrammaticNavigationIntent: () => void;
  onOpenReady?: (open: (() => void) | null) => void;
};

export const useMessageListSearch = ({
  messages,
  vListRef,
  onProgrammaticNavigationIntent,
  onOpenReady,
}: UseMessageListSearchOptions) => {
  const messageSearch = useMessageSearch(messages);
  const globalSearch = useOptionalGlobalSearch();
  const navigateToMatch = useCallback(
    (match: { messageId: MessageId; messageIndex: number } | null) => {
      if (!match) return;
      onProgrammaticNavigationIntent();
      vListRef.current?.scrollToIndex(match.messageIndex, { align: "center" });
    },
    [onProgrammaticNavigationIntent, vListRef],
  );
  const goToNextMatch = messageSearch.goToNext;
  const goToNext = useCallback(() => navigateToMatch(goToNextMatch()), [goToNextMatch, navigateToMatch]);
  const goToPreviousMatch = messageSearch.goToPrevious;
  const goToPrevious = useCallback(() => navigateToMatch(goToPreviousMatch()), [goToPreviousMatch, navigateToMatch]);
  const openMessageSearch = messageSearch.open;
  const open = useCallback(() => {
    globalSearch?.closeSearch();
    openMessageSearch();
  }, [globalSearch, openMessageSearch]);

  useEffect(() => {
    onOpenReady?.(open);
    return () => onOpenReady?.(null);
  }, [onOpenReady, open]);

  return {
    ...messageSearch,
    element: (
      <MessageSearchBar
        isOpen={messageSearch.isOpen}
        queryState={{ value: messageSearch.query, onChange: messageSearch.setQuery }}
        matchState={{ count: messageSearch.matchCount, activeIndex: messageSearch.activeMatchIndex }}
        focusRequestKey={messageSearch.focusRequestKey}
        onNext={goToNext}
        onPrevious={goToPrevious}
        onClose={messageSearch.close}
      />
    ),
  };
};
