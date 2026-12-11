import { useCallback, useMemo, useState } from "react";
import type { Message } from "@/types/chat";
import type { MessageId } from "@/types/semantic-types.gen";
import { extractDisplayText } from "../../components/messageItemUtils";

export type MessageSearchMatch = {
  messageId: MessageId;
  messageIndex: number;
  textIndex: number;
};

const findMessageMatches = (message: Message, messageIndex: number, query: string): MessageSearchMatch[] => {
  if (!message.id || !query) return [];

  const text = extractDisplayText(message);
  const lowerText = text.toLowerCase();
  const lowerQuery = query.toLowerCase();
  const matches: MessageSearchMatch[] = [];
  let textIndex = lowerText.indexOf(lowerQuery);

  while (textIndex !== -1) {
    matches.push({ messageId: message.id, messageIndex, textIndex });
    textIndex = lowerText.indexOf(lowerQuery, textIndex + lowerQuery.length);
  }

  return matches;
};

export const buildMessageSearchMatches = (messages: Message[], query: string): MessageSearchMatch[] => {
  const normalizedQuery = query.trim();
  if (!normalizedQuery) return [];

  return messages.flatMap((message, messageIndex) => findMessageMatches(message, messageIndex, normalizedQuery));
};

export const useMessageSearch = (messages: Message[]) => {
  const [query, setQueryState] = useState("");
  const [activeMatchIndex, setActiveMatchIndex] = useState(0);
  const [isOpen, setIsOpen] = useState(false);
  const [focusRequestKey, setFocusRequestKey] = useState(0);
  const matches = useMemo(() => buildMessageSearchMatches(messages, query), [messages, query]);
  const resolvedActiveMatchIndex = matches.length === 0 ? -1 : Math.min(activeMatchIndex, matches.length - 1);

  const setQuery = useCallback((nextQuery: string) => {
    setQueryState(nextQuery);
    setActiveMatchIndex(0);
  }, []);

  const goToNext = useCallback(() => {
    if (matches.length === 0) return null;
    const nextIndex = resolvedActiveMatchIndex < 0 ? 0 : (resolvedActiveMatchIndex + 1) % matches.length;
    setActiveMatchIndex(nextIndex);
    return matches[nextIndex] ?? null;
  }, [matches, resolvedActiveMatchIndex]);

  const goToPrevious = useCallback(() => {
    if (matches.length === 0) return null;
    const previousIndex =
      resolvedActiveMatchIndex <= 0 ? matches.length - 1 : (resolvedActiveMatchIndex - 1) % matches.length;
    setActiveMatchIndex(previousIndex);
    return matches[previousIndex] ?? null;
  }, [matches, resolvedActiveMatchIndex]);

  const open = useCallback(() => {
    setIsOpen(true);
    setFocusRequestKey((current) => current + 1);
  }, []);

  const close = useCallback(() => {
    setIsOpen(false);
  }, []);

  return {
    query,
    setQuery,
    matches,
    matchCount: matches.length,
    activeMatchIndex: resolvedActiveMatchIndex,
    activeMatch: resolvedActiveMatchIndex >= 0 ? (matches[resolvedActiveMatchIndex] ?? null) : null,
    goToNext,
    goToPrevious,
    isOpen,
    open,
    close,
    focusRequestKey,
  };
};
