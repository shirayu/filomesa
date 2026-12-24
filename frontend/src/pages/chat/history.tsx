import { Archive, Search } from "lucide-react";
import { type MouseEvent, useCallback, useEffect } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate } from "react-router";
import { PageSection, PageState } from "@/components/layout/body";
import { ListPageTemplate, PageTemplateSection } from "@/components/layout/page-templates";
import { RouteDisplayIcon } from "@/components/RouteDisplayIcon";
import { Button } from "@/components/ui/button";
import { getRouteDisplayIcon, getRouteDisplayTone } from "@/constants/route-meta";
import { ROUTES } from "@/constants/routes.gen";
import { HistoryResultContent } from "@/features/chat/history-components";
import {
  type ChatHistoryPageSize,
  type ChatHistoryUrlState,
  parseChatHistoryUrlState,
  serializeChatHistoryUrlState,
} from "@/features/chat/history-url-state";
import { usePagedChatSessionList } from "@/features/chat/sessions/useChatSessionQueries";
import { useGlobalSearch } from "@/hooks/useGlobalSearch";
import { usePageTitle } from "@/hooks/usePageTitle";
import { useSafeSearchParams } from "@/hooks/useSafeSearchParams";
import { useTempChatNavigationGuard } from "@/hooks/useTempChatNavigationGuard";
import { useDateTime } from "@/lib/datetime";
import type { ChatSessionSort } from "@/types/api/types.gen";

export const ChatHistoryPage = () => {
  const { t } = useTranslation();
  usePageTitle(t("chat.sessions.title"));
  const navigate = useNavigate();
  const { confirmNavigation } = useTempChatNavigationGuard();
  const { openSearch } = useGlobalSearch();
  const [searchParams, setSearchParams] = useSafeSearchParams();
  const urlState = parseChatHistoryUrlState(searchParams);
  const { page, pageSize, sort } = urlState;
  const { sessions, isLoading, isFetching, error, refetch, totalCount } = usePagedChatSessionList({
    page,
    limit: pageSize,
    sort,
  });
  const { formatDisplay } = useDateTime();
  const HistoryIcon = getRouteDisplayIcon(ROUTES.CHAT_HISTORY);
  const historyTone = getRouteDisplayTone(ROUTES.CHAT_HISTORY);

  const handleLinkClick = (event: MouseEvent<HTMLAnchorElement>, target: string) => {
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    confirmNavigation(() => navigate(target));
  };

  const totalPages = Math.max(1, Math.ceil(totalCount / pageSize));
  const lastAvailablePage = totalPages - 1;
  const updateUrlState = useCallback(
    (nextState: Partial<ChatHistoryUrlState>, replace = false) => {
      setSearchParams(serializeChatHistoryUrlState({ ...urlState, ...nextState }, searchParams), { replace });
    },
    [searchParams, setSearchParams, urlState],
  );
  const handlePageChange = (nextPage: number) => updateUrlState({ page: nextPage });
  const handlePageSizeChange = (nextPageSize: ChatHistoryPageSize) =>
    updateUrlState({ page: 0, pageSize: nextPageSize });
  const handleSortChange = (value: ChatSessionSort) => updateUrlState({ page: 0, sort: value });
  const handleSearchMessages = () => openSearch("chat");

  useEffect(() => {
    if (!isLoading && page > lastAvailablePage) {
      // biome-ignore lint/nursery/useReactCompiler: clamps the page through the router URL, which cannot be updated during render
      updateUrlState({ page: lastAvailablePage }, true);
    }
  }, [isLoading, lastAvailablePage, page, updateUrlState]);

  if (isLoading) {
    return (
      <ListPageTemplate
        header={{ title: t("chat.sessions.title"), icon: HistoryIcon, iconClassName: historyTone.icon }}
      >
        <PageTemplateSection>
          <PageSection className="mt-4" contentClassName="space-y-3">
            <div className="h-20 animate-pulse rounded-lg border border-border bg-muted/40" />
            <div className="h-20 animate-pulse rounded-lg border border-border bg-muted/40" />
            <PageState variant="loading">{t("chat.sessions.loading")}</PageState>
          </PageSection>
        </PageTemplateSection>
      </ListPageTemplate>
    );
  }

  if (error) {
    return (
      <ListPageTemplate
        header={{ title: t("chat.sessions.title"), icon: HistoryIcon, iconClassName: historyTone.icon }}
      >
        <PageTemplateSection>
          <PageState variant="error" className="min-h-52 flex-col gap-3">
            <span>{t("chat.sessions.loadError")}</span>
            <Button type="button" variant="outline" onClick={() => void refetch()}>
              {t("common.actions.retry")}
            </Button>
          </PageState>
        </PageTemplateSection>
      </ListPageTemplate>
    );
  }

  return (
    <ListPageTemplate
      header={{
        title: t("chat.sessions.title"),
        icon: HistoryIcon,
        iconClassName: historyTone.icon,
        iconSurfaceClassName: historyTone.surface,
      }}
      actions={
        <>
          <Button asChild variant="outline">
            <Link to={ROUTES.EXPORTS}>
              <Archive className="mr-2 h-4 w-4" />
              {t("chat.sessions.exportSessions")}
            </Link>
          </Button>
          <Button asChild variant="outline">
            <Link to={ROUTES.MEDIA}>
              <RouteDisplayIcon route={ROUTES.MEDIA} className="mr-2 h-4 w-4" />
              {t("navigation.myMedia")}
            </Link>
          </Button>
          <Button variant="outline" onClick={handleSearchMessages}>
            <Search className="mr-2 h-4 w-4" />
            {t("chat.sessions.searchMessages")}
          </Button>
        </>
      }
    >
      <PageTemplateSection>
        <div>
          <HistoryResultContent
            data={{
              sessions,
              page,
              pageSize,
              totalPages,
              isFetching,
              totalCount,
              sort,
            }}
            interaction={{
              formatDisplay,
              onPageChange: handlePageChange,
              onPageSizeChange: handlePageSizeChange,
              onSortChange: handleSortChange,
              onNavigate: handleLinkClick,
            }}
          />
        </div>
      </PageTemplateSection>
    </ListPageTemplate>
  );
};
