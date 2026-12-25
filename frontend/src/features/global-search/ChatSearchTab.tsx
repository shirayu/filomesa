import { useQueryClient } from "@tanstack/react-query";
import { Loader2, Search } from "lucide-react";
import type { MouseEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate } from "react-router";
import { VList } from "virtua";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { ROUTES } from "@/constants/routes.gen";
import { useTempChatNavigationGuard } from "@/hooks/useTempChatNavigationGuard";
import { buildChatUrl } from "@/lib/chatUrl";
import { useDateTime } from "@/lib/datetime";
import type { CrossSessionSearchChatMessageResult } from "@/types/api/types.gen";
import { useGlobalChatSearchPort } from "./globalChatSearchPort";
import { useGlobalChatSearch } from "./useGlobalChatSearch";

interface ChatSearchTabProps {
  query: string;
  onNavigateToResult: () => void;
}

export const ChatSearchTab = ({ query, onNavigateToResult }: ChatSearchTabProps) => {
  const { t } = useTranslation();
  const { formatDisplay } = useDateTime();
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const { confirmNavigation } = useTempChatNavigationGuard();
  const { reconcileSession } = useGlobalChatSearchPort();
  const { results, isSearching, hasMore, loadMore, resultListResetVersion, renderSnippet } = useGlobalChatSearch(query);

  const handleResultClick = (
    event: MouseEvent<HTMLAnchorElement>,
    result: CrossSessionSearchChatMessageResult,
    href: string,
  ) => {
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    const sessionId = result.session_id;
    confirmNavigation(() => {
      // Explicit trigger, not just a fallback on the URL param changing: selecting a search
      // result inside the session already open does not change the route param, so React
      // Query's queryKey-driven refetch would otherwise never run for that case.
      void reconcileSession(queryClient, sessionId);
      void navigate(href);
      onNavigateToResult();
    });
  };

  if (!query.trim()) {
    return (
      <div className="flex h-[420px] flex-col items-center justify-center text-center text-muted-foreground">
        <Search className="mb-3 h-10 w-10" aria-hidden="true" />
        <p className="text-sm">{t("globalSearch.search.placeholder")}</p>
      </div>
    );
  }

  if (results.length === 0 && !isSearching) {
    return (
      <div className="flex h-[420px] items-center justify-center text-center text-muted-foreground">
        {t("globalSearch.search.noResults")}
      </div>
    );
  }

  if (results.length === 0) {
    return (
      <div
        className="flex h-[420px] items-center justify-center text-center text-muted-foreground"
        data-testid="global-search-chat-results"
      >
        <Loader2 className="mr-2 h-5 w-5 animate-spin" aria-hidden="true" />
        <span>{t("globalSearch.search.searching")}</span>
      </div>
    );
  }

  return (
    <div className="flex h-[420px] min-h-0 flex-col" data-testid="global-search-chat-results">
      <VList
        key={resultListResetVersion}
        data={results}
        className="min-h-0 min-w-0 flex-1 overflow-y-auto pr-1"
        data-testid="global-search-chat-scroll-owner"
        data-scroll-owner="global-search-chat"
      >
        {(result) => {
          const { message, snippet, session_title: sessionTitle } = result;
          const href = buildChatUrl({
            basePath: `${ROUTES.CHAT}/${result.session_id}`,
            messageId: message.id ?? undefined,
          });
          const resultKey = `${result.session_id}:${message.id ?? `${message.created_at ?? "unknown"}:${snippet}`}`;
          return (
            <Link
              key={resultKey}
              to={href}
              onClick={(event) => handleResultClick(event, result, href)}
              className="mb-2 block w-full rounded-md p-3 text-left transition-colors hover:bg-accent"
              data-testid="global-search-chat-result-row"
              data-result-key={resultKey}
            >
              <div className="mb-1 flex flex-wrap items-center gap-2">
                <Badge variant="secondary" className="text-[11px] font-medium">
                  {t(`chat.roles.${message.role}`)}
                </Badge>
                {message.created_at && (
                  <span className="text-xs text-muted-foreground">{formatDisplay(message.created_at)}</span>
                )}
                <Badge variant="outline" className="text-[11px] font-normal">
                  {sessionTitle ?? t("globalSearch.search.unknownSession")}
                </Badge>
              </div>
              <div className="line-clamp-3 text-sm leading-relaxed">{renderSnippet(snippet)}</div>
            </Link>
          );
        }}
      </VList>
      {isSearching && (
        <div className="flex shrink-0 items-center justify-center py-3 text-muted-foreground">
          <Loader2 className="mr-2 h-5 w-5 animate-spin" aria-hidden="true" />
          <span>{t("globalSearch.search.searching")}</span>
        </div>
      )}
      {!isSearching && hasMore && (
        <div className="flex shrink-0 justify-center py-3">
          <Button type="button" variant="outline" onClick={loadMore}>
            {t("globalSearch.search.loadMore")}
          </Button>
        </div>
      )}
    </div>
  );
};
