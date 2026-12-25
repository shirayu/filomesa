import { MoreHorizontal, Pencil } from "lucide-react";
import type { MouseEvent } from "react";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link, useLocation, useNavigate } from "react-router";
import { VList } from "virtua";
import { getSidebarLinkState } from "@/components/layout/sidebar/sidebarLinkState";
import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { SurfaceIconButton } from "@/components/ui/surface-icon-button";
import { ROUTES } from "@/constants/routes.gen";
import { useInfiniteChatSessionList } from "@/features/chat/sessions/useChatSessionQueries";
import { useNavigationActive } from "@/hooks/useNavigationActive";
import { useTempChatNavigationGuard } from "@/hooks/useTempChatNavigationGuard";
import { useUserSetting } from "@/hooks/useUserSetting";
import { useDateTime } from "@/lib/datetime";
import { cn } from "@/lib/utils";
import type { SessionId } from "@/types/semantic-types.gen";
import { SESSION_MUTATION_AVAILABILITY } from "./chatSaveCoordinator";
import { DeleteSessionButton } from "./DeleteSessionButton";
import { DeleteSessionDialog } from "./DeleteSessionDialog";
import { SidebarTitleEditor } from "./SidebarTitleEditor";
import type { SessionDepartureCommand } from "./sessionDeparture";
import { useSessionMutationAvailability } from "./useSessionMutationAvailability";

interface ChatSessionListProps {
  maxItems?: number;
  onNavigate?: () => void;
  departureCommand?: SessionDepartureCommand;
  onOverlayOpenChange?: (overlayKey: string, open: boolean) => void;
}

export const ChatSessionList = ({
  maxItems = 5,
  onNavigate,
  departureCommand,
  onOverlayOpenChange,
}: ChatSessionListProps) => {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const location = useLocation();
  const { isActive } = useNavigationActive();
  const { confirmNavigation } = useTempChatNavigationGuard();
  const { setting } = useUserSetting();
  const { sessions, isLoading, fetchNextPage, hasNextPage, isFetchingNextPage } = useInfiniteChatSessionList({
    limit: maxItems,
  });
  const { formatDisplay } = useDateTime();
  const [editingSessionId, setEditingSessionId] = useState<SessionId | null>(null);
  const [deleteDialogOpen, setDeleteDialogOpen] = useState(false);
  const [openMenuSessionId, setOpenMenuSessionId] = useState<SessionId | null>(null);
  const [sessionToDelete, setSessionToDelete] = useState<SessionId | null>(null);
  const displaySessions = sessions;
  const canShowMore = Boolean(hasNextPage);
  const currentSessionId = displaySessions.find((session) =>
    isActive(`${ROUTES.CHAT}/${session.id}`, { ignoreFragment: true }),
  )?.id;
  const currentSessionMutationAvailability = useSessionMutationAvailability(currentSessionId);
  const currentSessionMutationUnavailableReason =
    currentSessionMutationAvailability === SESSION_MUTATION_AVAILABILITY.CANONICAL_UPDATE_REQUIRED
      ? t("chat.remoteChange.canonicalUpdateRequired")
      : undefined;
  const listKey = [
    location.pathname,
    setting.settings.chat.session_display.show_session_message_count,
    setting.settings.chat.session_display.show_session_preview,
  ].join("|");

  const hasOpenOverlay = deleteDialogOpen || openMenuSessionId !== null;
  useEffect(() => {
    onOverlayOpenChange?.("chat-session-actions", hasOpenOverlay);
    return () => onOverlayOpenChange?.("chat-session-actions", false);
  }, [hasOpenOverlay, onOverlayOpenChange]);

  const handleSessionClick = (event: MouseEvent<HTMLAnchorElement>, sessionId: SessionId) => {
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    if (editingSessionId === sessionId) return;
    confirmNavigation(() => {
      void navigate(`${ROUTES.CHAT}/${sessionId}`);
      onNavigate?.();
    });
  };

  const handleShowMore = () => {
    if (!hasNextPage || isFetchingNextPage) return;
    void fetchNextPage();
  };

  const isCurrentSession = (sessionId: SessionId) => {
    return currentSessionId === sessionId;
  };

  const handleStartEdit = (e: React.MouseEvent, sessionId: SessionId) => {
    e.stopPropagation();
    setEditingSessionId(sessionId);
  };

  const handleFinishEdit = () => {
    setEditingSessionId(null);
  };

  const handleDeleteClick = (sessionId: SessionId) => {
    if (isCurrentSession(sessionId) && currentSessionMutationUnavailableReason) return;
    setSessionToDelete(sessionId);
    setDeleteDialogOpen(true);
  };

  if (isLoading) {
    return (
      <div className="px-3 py-2">
        <p className="text-xs text-muted-foreground">{t("chat.sessions.loading")}</p>
      </div>
    );
  }

  return (
    <div className="flex h-full min-h-0 flex-col">
      <VList
        key={listKey}
        data={displaySessions}
        className="min-h-0 flex-1 overflow-y-auto"
        data-testid="virtua-session-scroll-owner"
        data-scroll-owner="chat-sessions"
      >
        {(session) => {
          const isEditing = editingSessionId === session.id;
          const activeState = getSidebarLinkState(isCurrentSession(session.id));
          const persistedMutationUnavailableReason = isCurrentSession(session.id)
            ? currentSessionMutationUnavailableReason
            : undefined;
          return (
            <div key={session.id} data-testid="virtua-session-row" data-session-id={session.id} className="pb-1">
              <div
                data-testid="chat-session-row"
                data-contextual-owner
                className={cn(
                  "group relative w-full rounded-md text-sm transition-colors",
                  activeState.activeClassName,
                  !activeState.ariaCurrent && "hover:bg-accent/50",
                )}
              >
                {isEditing ? (
                  <div className="flex items-center w-full px-3 py-1.5">
                    <div className="flex-1 min-w-0">
                      <SidebarTitleEditor
                        sessionId={session.id}
                        currentTitle={session.title}
                        onFinish={handleFinishEdit}
                        persistedMutationUnavailableReason={persistedMutationUnavailableReason}
                      />
                    </div>
                  </div>
                ) : (
                  <>
                    <Link
                      to={`${ROUTES.CHAT}/${session.id}`}
                      onClick={(event) => handleSessionClick(event, session.id)}
                      className="flex items-center w-full px-3 py-1.5 text-left rounded-md"
                      aria-current={activeState.ariaCurrent}
                    >
                      <div className="flex-1 min-w-0 group-hover:pr-12">
                        <div className="font-medium truncate">
                          {session.title || formatDisplay(session.last_activity)}
                        </div>
                        {setting.settings.chat.session_display.show_session_message_count && session.metadata && (
                          <div className="text-xs text-muted-foreground">
                            {t("chat.sessions.messageCount", { count: session.metadata.message_count })}
                          </div>
                        )}
                        {setting.settings.chat.session_display.show_session_preview && session.preview && (
                          <div className="text-xs text-muted-foreground truncate">{session.preview}</div>
                        )}
                      </div>
                    </Link>
                    <div className="contextual-actions absolute right-2 top-1/2 -translate-y-1/2 z-10 flex items-center gap-0.5">
                      {/* lint: button-size-exempt - matches sibling contextual-action row (delete, menu) desktop size */}
                      <SurfaceIconButton
                        size="icon"
                        className="contextual-action h-6 w-6 bg-background text-foreground hover:text-destructive"
                        onClick={(e) => handleStartEdit(e, session.id)}
                        disabled={Boolean(persistedMutationUnavailableReason)}
                        aria-label={t("chat.sessions.editTitle")}
                        title={persistedMutationUnavailableReason ?? t("chat.sessions.editTitle")}
                        data-testid="chat-session-edit-title-button"
                      >
                        <Pencil className="h-3 w-3" />
                      </SurfaceIconButton>
                      <DeleteSessionButton
                        onDelete={() => handleDeleteClick(session.id)}
                        size="icon"
                        className="contextual-action h-6 w-6 bg-background text-foreground"
                        iconClassName="h-3 w-3"
                        persistedMutationUnavailableReason={persistedMutationUnavailableReason}
                      />
                      <DropdownMenu onOpenChange={(open) => setOpenMenuSessionId(open ? session.id : null)}>
                        <DropdownMenuTrigger asChild>
                          <SurfaceIconButton
                            size="icon"
                            className="contextual-menu-trigger touch-target h-7 w-7 md:h-6 md:w-6 bg-background text-foreground"
                            disabled={Boolean(persistedMutationUnavailableReason)}
                            aria-label={t("common.labels.actions")}
                            title={persistedMutationUnavailableReason ?? t("common.labels.actions")}
                          >
                            <MoreHorizontal className="h-3 w-3" />
                          </SurfaceIconButton>
                        </DropdownMenuTrigger>
                        <DropdownMenuContent align="end">
                          <DropdownMenuItem
                            disabled={Boolean(persistedMutationUnavailableReason)}
                            onSelect={() => setEditingSessionId(session.id)}
                          >
                            <Pencil />
                            {t("chat.sessions.editTitle")}
                          </DropdownMenuItem>
                          <DropdownMenuItem
                            className="text-destructive focus:text-destructive"
                            disabled={Boolean(persistedMutationUnavailableReason)}
                            onSelect={() => handleDeleteClick(session.id)}
                          >
                            {t("chat.sessions.deleteSession")}
                          </DropdownMenuItem>
                        </DropdownMenuContent>
                      </DropdownMenu>
                    </div>
                  </>
                )}
              </div>
            </div>
          );
        }}
      </VList>

      <DeleteSessionDialog
        open={deleteDialogOpen}
        onOpenChange={setDeleteDialogOpen}
        sessionId={sessionToDelete}
        departureCommand={departureCommand}
        persistedMutationUnavailableReason={
          sessionToDelete && isCurrentSession(sessionToDelete) ? currentSessionMutationUnavailableReason : undefined
        }
      />
      {canShowMore && (
        <Button
          variant="ghost"
          size="sm"
          className="mt-1 w-full shrink-0 justify-center"
          onClick={handleShowMore}
          disabled={isFetchingNextPage}
        >
          {isFetchingNextPage ? t("chat.sessions.loadingMore") : t("chat.sessions.showMore")}
        </Button>
      )}
    </div>
  );
};
