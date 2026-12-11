import { Search } from "lucide-react";
import type { MouseEvent } from "react";
import { useTranslation } from "react-i18next";
import { Link, useNavigate } from "react-router";
import { getSidebarLinkState } from "@/components/layout/sidebar/sidebarLinkState";
import { getRouteDisplayIcon } from "@/constants/route-meta";
import { ROUTES } from "@/constants/routes.gen";
import { useGlobalSearch } from "@/hooks/useGlobalSearch";
import { useNavigationActive } from "@/hooks/useNavigationActive";
import { useTempChatNavigationGuard } from "@/hooks/useTempChatNavigationGuard";
import { cn } from "@/lib/utils";

interface ChatSessionQuickActionsProps {
  onNavigate?: () => void;
  collapsed?: boolean;
}

export const ChatSessionQuickActions = ({ onNavigate, collapsed = false }: ChatSessionQuickActionsProps) => {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const { confirmNavigation } = useTempChatNavigationGuard();
  const { openSearch } = useGlobalSearch();
  const { isActive } = useNavigationActive();

  const historyState = getSidebarLinkState(isActive(ROUTES.CHAT_HISTORY));
  const mediaState = getSidebarLinkState(isActive(ROUTES.MEDIA));
  const modelsState = getSidebarLinkState(isActive(ROUTES.MODELS_ROOT));
  const HistoryIcon = getRouteDisplayIcon(ROUTES.CHAT_HISTORY);
  const MediaIcon = getRouteDisplayIcon(ROUTES.MEDIA);
  const ModelsIcon = getRouteDisplayIcon(ROUTES.MODELS_ROOT);

  const handleLinkClick = (event: MouseEvent<HTMLAnchorElement>, target: string) => {
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    confirmNavigation(() => {
      navigate(target);
      onNavigate?.();
    });
  };

  const handleSearchMessages = () => {
    openSearch("chat");
  };

  const itemClassName = cn(
    "flex min-w-0 items-center justify-center rounded-md text-sm transition-colors cursor-pointer",
    collapsed ? "size-8 mx-auto" : "h-9 px-0",
  );

  return (
    <div className={cn("grid mb-2", collapsed ? "grid-cols-1 gap-1" : "grid-cols-4 gap-1")}>
      <Link
        to={ROUTES.CHAT_HISTORY}
        onClick={(event) => handleLinkClick(event, ROUTES.CHAT_HISTORY)}
        className={cn(itemClassName, historyState.activeClassName, !historyState.ariaCurrent && "hover:bg-accent/50")}
        title={t("chat.sessions.viewAll")}
        aria-label={t("chat.sessions.viewAll")}
        aria-current={historyState.ariaCurrent}
      >
        <HistoryIcon className="h-4 w-4 shrink-0" />
      </Link>

      <button
        type="button"
        onClick={handleSearchMessages}
        className={cn(itemClassName, "hover:bg-accent/50")}
        title={t("chat.sessions.searchMessages")}
        aria-label={t("chat.sessions.searchMessages")}
      >
        <Search className="h-4 w-4 shrink-0" />
      </button>

      <Link
        to={ROUTES.MEDIA}
        onClick={(event) => handleLinkClick(event, ROUTES.MEDIA)}
        className={cn(itemClassName, mediaState.activeClassName, !mediaState.ariaCurrent && "hover:bg-accent/50")}
        title={t("navigation.myMedia")}
        aria-label={t("navigation.myMedia")}
        aria-current={mediaState.ariaCurrent}
      >
        <MediaIcon className="h-4 w-4 shrink-0" />
      </Link>

      <Link
        to={ROUTES.MODELS_ROOT}
        onClick={(event) => handleLinkClick(event, ROUTES.MODELS_ROOT)}
        className={cn(itemClassName, modelsState.activeClassName, !modelsState.ariaCurrent && "hover:bg-accent/50")}
        title={t("navigation.models")}
        aria-label={t("navigation.models")}
        aria-current={modelsState.ariaCurrent}
      >
        <ModelsIcon className="h-4 w-4 shrink-0" />
      </Link>
    </div>
  );
};
