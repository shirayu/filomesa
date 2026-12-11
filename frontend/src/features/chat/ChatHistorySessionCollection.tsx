import { Download, Trash2, X } from "lucide-react";
import type { MouseEvent } from "react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { CheckboxSelectionRail } from "@/components/ui/checkbox-selection-rail";
import { SurfaceIconButton } from "@/components/ui/surface-icon-button";
import { ROUTES } from "@/constants/routes.gen";
import { DeleteSessionButton } from "@/features/chat/sessions/DeleteSessionButton";
import { DeleteSessionDialog } from "@/features/chat/sessions/DeleteSessionDialog";
import type { ChatSessionResponse } from "@/types/api/types.gen";
import type { SessionId } from "@/types/semantic-types.gen";

type ChatHistorySessionCollectionData = {
  sessions: ChatSessionResponse[];
  allSessionsSelected: boolean;
  selectedSessionCount: number;
  selectedSessionIds: Set<SessionId>;
  isExporting: boolean;
  exportingSessionId: SessionId | null;
};

type ChatHistorySessionCollectionInteraction = {
  formatDisplay: (value: string) => string;
  onNavigate: (event: MouseEvent<HTMLAnchorElement>, target: string) => void;
  onToggleSession: (sessionId: SessionId, checked: boolean) => void;
  onToggleSelectAll: (checked: boolean) => void;
  onDeleteSelected: () => void;
  onClearSelection: () => void;
  onExportSelected: () => void;
  onExportSession: (sessionId: SessionId) => void;
};

type ChatHistorySessionCollectionProps = {
  data: ChatHistorySessionCollectionData;
  interaction: ChatHistorySessionCollectionInteraction;
};

export const ChatHistorySessionCollection = ({ data, interaction }: ChatHistorySessionCollectionProps) => {
  const { t } = useTranslation();
  const [sessionToDelete, setSessionToDelete] = useState<SessionId | null>(null);
  const { sessions, allSessionsSelected, selectedSessionCount, selectedSessionIds, isExporting, exportingSessionId } =
    data;
  const {
    formatDisplay,
    onNavigate,
    onToggleSession,
    onToggleSelectAll,
    onDeleteSelected,
    onClearSelection,
    onExportSelected,
    onExportSession,
  } = interaction;

  return (
    <>
      <div className="flex flex-wrap items-center gap-2 px-4 py-1 text-sm text-muted-foreground">
        <Checkbox
          checked={allSessionsSelected ? true : selectedSessionCount > 0 ? "indeterminate" : false}
          onCheckedChange={(checked) => onToggleSelectAll(checked === true)}
          aria-label={t("chat.sessions.bulk.selectAll")}
        />
        <span>{t("chat.sessions.bulk.selectAll")}</span>
        {selectedSessionCount > 0 ? (
          <fieldset className="flex flex-wrap items-center gap-2" aria-label={t("chat.sessions.bulk.actionBar")}>
            <span className="font-semibold">
              {t("chat.sessions.bulk.selectedCount", { count: selectedSessionCount })}
            </span>
            <span className="text-xs">{t("chat.sessions.bulk.pageScope")}</span>
            <Button type="button" variant="ghost" size="sm" onClick={onClearSelection} disabled={isExporting}>
              <X className="h-4 w-4" />
              {t("chat.sessions.bulk.clear")}
            </Button>
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={isExporting}
              onClick={onExportSelected}
              aria-busy={isExporting}
            >
              <Download className="h-4 w-4" />
              {isExporting ? t("chat.sessions.bulk.exporting") : t("chat.sessions.bulk.export")}
            </Button>
            {/* lint: destructive-action-variant-exempt - opens DeleteSessionsDialog; its confirm action carries the destructive affordance */}
            <Button
              type="button"
              variant="ghost"
              size="sm"
              className="hover:text-destructive"
              disabled={isExporting}
              onClick={onDeleteSelected}
            >
              <Trash2 className="h-4 w-4" />
              {t("chat.sessions.bulk.delete")}
            </Button>
          </fieldset>
        ) : null}
      </div>
      <ul aria-label={t("chat.sessions.collectionLabel")} className="space-y-3">
        {sessions.map((session) => (
          <li key={session.id} data-testid="history-session-row">
            <div className="group relative flex min-w-0 items-stretch overflow-hidden rounded-xl border border-border/60 bg-card shadow-sm transition-all hover:border-primary/40 hover:bg-accent/20 hover:shadow-md">
              <CheckboxSelectionRail
                id={`chat-history-session-${session.id}`}
                checked={selectedSessionIds.has(session.id)}
                onCheckedChange={(checked) => onToggleSession(session.id, checked === true)}
                aria-label={t("chat.sessions.bulk.selectSession", {
                  title: session.title || t("chat.sessions.untitled"),
                })}
              />
              <Link
                to={`${ROUTES.CHAT}/${session.id}`}
                onClick={(event) => onNavigate(event, `${ROUTES.CHAT}/${session.id}`)}
                data-testid="history-session-link"
                className="min-w-0 flex-1 p-4 pr-24 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring"
              >
                <div className="min-w-0">
                  <div className="flex min-w-0 items-center gap-3">
                    <h3 className="min-w-0 flex-1 truncate font-semibold text-foreground">
                      {session.title || t("chat.sessions.untitled")}
                    </h3>
                    <time
                      dateTime={session.last_activity}
                      className="shrink-0 text-xs text-muted-foreground"
                      title={t("chat.sessions.lastActivityLabel")}
                    >
                      {formatDisplay(session.last_activity)}
                    </time>
                  </div>
                  <p className="mt-2 line-clamp-2 text-sm leading-6 text-muted-foreground">
                    {session.preview || t("chat.sessions.noPreview")}
                  </p>
                  {session.metadata && (
                    <p className="mt-1 text-xs text-muted-foreground">
                      {t("chat.sessions.messageCount", { count: session.metadata.message_count })}
                    </p>
                  )}
                </div>
              </Link>
              <div className="absolute right-3 top-1/2 z-10 flex -translate-y-1/2 items-center gap-1">
                <SurfaceIconButton
                  size="icon-sm"
                  onClick={(event) => {
                    event.stopPropagation();
                    onExportSession(session.id);
                  }}
                  disabled={isExporting}
                  aria-busy={exportingSessionId === session.id}
                  aria-label={t("chat.sessions.download")}
                  title={t("chat.sessions.download")}
                >
                  <Download className="h-4 w-4" />
                </SurfaceIconButton>
                <DeleteSessionButton onDelete={() => setSessionToDelete(session.id)} size="icon" />
              </div>
            </div>
          </li>
        ))}
      </ul>
      <DeleteSessionDialog
        open={sessionToDelete !== null}
        onOpenChange={(open) => {
          if (!open) setSessionToDelete(null);
        }}
        sessionId={sessionToDelete}
      />
    </>
  );
};
