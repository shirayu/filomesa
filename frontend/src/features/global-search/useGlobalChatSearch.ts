import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { useApiErrorHandler } from "@/hooks/api/useApiErrorHandler";
import { useDebounce } from "@/hooks/useDebounce";
import { useLatestRef } from "@/hooks/useLatestRef";
import type { CrossSessionSearchChatMessageResult } from "@/types/api/types.gen";
import { buildSnippet, highlightText } from "@/utils/highlight";
import { splitOnWhitespace } from "@/utils/whitespace";
import { useGlobalChatSearchPort } from "./globalChatSearchPort";

const PAGE_SIZE = 20;

export interface UseGlobalChatSearchResult {
  results: CrossSessionSearchChatMessageResult[];
  totalCount: number;
  isSearching: boolean;
  hasMore: boolean;
  loadMore: () => void;
  resultListResetVersion: number;
  renderSnippet: (text: string) => React.ReactNode;
  renderHighlight: (text: string) => React.ReactNode;
}

/**
 * Cross-session chat message search for the global search modal. Always searches all
 * sessions via searchAllChatMessages; "load more" accumulates offset in PAGE_SIZE steps.
 * See docs/frontend/architecture/ui.md for the global-search main-shell ownership contract.
 */
export const useGlobalChatSearch = (query: string): UseGlobalChatSearchResult => {
  const { t } = useTranslation();
  const { searchMessages } = useGlobalChatSearchPort();
  const { handleError } = useApiErrorHandler("chat");
  const [results, setResults] = useState<CrossSessionSearchChatMessageResult[]>([]);
  const [totalCount, setTotalCount] = useState(0);
  const [isSearching, setIsSearching] = useState(false);
  const [offset, setOffset] = useState(0);
  const [resultListResetVersion, setResultListResetVersion] = useState(0);
  const requestGeneration = useRef(0);
  // handleError/the translated error message are read at call time inside the async
  // continuation, not as effect dependencies: an unstable function identity across renders
  // (e.g. a fresh arrow function from a test's translation mock) must not force this effect to
  // keep re-running.
  const handleErrorRef = useLatestRef(handleError);
  const searchFailedMessageRef = useLatestRef(t("error.chat.searchFailed"));

  const debouncedQuery = useDebounce(query, 300);
  const previousQueryRef = useRef(debouncedQuery);

  useEffect(() => {
    const generation = requestGeneration.current + 1;
    requestGeneration.current = generation;
    const isCurrentRequest = () => requestGeneration.current === generation;

    // A new (debounced) query always restarts pagination from the first page; only a
    // loadMore()-driven offset change should keep accumulating results.
    const isNewQuery = previousQueryRef.current !== debouncedQuery;
    previousQueryRef.current = debouncedQuery;
    const effectiveOffset = isNewQuery ? 0 : offset;
    if (isNewQuery && offset !== 0) {
      setResultListResetVersion((previous) => previous + 1);
      setOffset(0);
      return;
    }

    if (isNewQuery) {
      setResultListResetVersion((previous) => previous + 1);
    }

    const trimmedQuery = debouncedQuery.trim();
    if (!trimmedQuery) {
      // biome-ignore lint/nursery/useReactCompiler: owns a remote search request and its loading, result and pagination lifecycle
      setResults((previous) => (previous.length === 0 ? previous : []));
      setTotalCount((previous) => (previous === 0 ? previous : 0));
      setIsSearching((previous) => (previous ? false : previous));
      return;
    }

    setIsSearching(true);
    const terms = splitOnWhitespace(trimmedQuery);

    searchMessages(terms, effectiveOffset, PAGE_SIZE)
      .then((response) => {
        if (!isCurrentRequest()) return;
        setResults((previous) => (effectiveOffset === 0 ? response.results : [...previous, ...response.results]));
        setTotalCount(response.total_count);
      })
      .catch((error: unknown) => {
        if (!isCurrentRequest()) return;
        handleErrorRef.current(error, searchFailedMessageRef.current);
        if (effectiveOffset === 0) {
          setResultListResetVersion((previous) => previous + 1);
          setResults([]);
          setTotalCount(0);
        }
      })
      .finally(() => {
        if (isCurrentRequest()) setIsSearching(false);
      });
  }, [debouncedQuery, offset, searchMessages, handleErrorRef, searchFailedMessageRef]);

  const loadMore = useCallback(() => {
    setOffset((previous) => previous + PAGE_SIZE);
  }, []);

  const renderSnippet = useCallback(
    (text: string) => {
      const snippet = buildSnippet(text, debouncedQuery);
      return highlightText(snippet, debouncedQuery);
    },
    [debouncedQuery],
  );

  const renderHighlight = useCallback((text: string) => highlightText(text, debouncedQuery), [debouncedQuery]);

  const hasMore = useMemo(() => results.length < totalCount, [results.length, totalCount]);

  return {
    results,
    totalCount,
    isSearching,
    hasMore,
    loadMore,
    resultListResetVersion,
    renderSnippet,
    renderHighlight,
  };
};
