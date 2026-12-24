import { MessageSquare } from "lucide-react";
import type { MouseEvent } from "react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { PageState } from "@/components/layout/body";
import { Button } from "@/components/ui/button";
import { PaginationControls } from "@/components/ui/pagination-controls";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { ROUTES } from "@/constants/routes.gen";
import { ChatHistorySessionCollection } from "@/features/chat/ChatHistorySessionCollection";
import { buildChatZipFilename } from "@/features/chat/chatExportFilename";
import {
  CHAT_HISTORY_PAGE_SIZE_OPTIONS,
  type ChatHistoryPageSize,
  isChatHistoryPageSize,
} from "@/features/chat/history-url-state";
import { useChatExport } from "@/features/chat/import-export/useChatExport";
import { chatSessionService } from "@/features/chat/sessions/chatSessionService";
import { DeleteSessionsDialog } from "@/features/chat/sessions/DeleteSessionsDialog";
import { useAdjustStateOnChange } from "@/hooks/useAdjustStateOnChange";
import { useNotificationActions } from "@/hooks/useNotifications";
import { downloadBlob } from "@/lib/downloadFile";
import { VALIDATION_ERROR_CODE } from "@/types/api/contracts.gen";
import type { ChatSessionResponse, ChatSessionSort } from "@/types/api/types.gen";
import { zChatSessionSort } from "@/types/api/zod.gen";
import { parseErrorResponse } from "@/types/errorResponse";
import type { SessionId } from "@/types/semantic-types.gen";

const SESSION_SORT_VALUES = zChatSessionSort.options;

const isSelectionLimitError = (error: unknown): boolean =>
  parseErrorResponse(error)?.error_code === VALIDATION_ERROR_CODE.FIELD_INVALID;

type HistoryResultContentProps = {
  data: {
    sessions: ChatSessionResponse[];
    page: number;
    pageSize: ChatHistoryPageSize;
    totalPages: number;
    isFetching: boolean;
    totalCount: number;
    sort: ChatSessionSort;
  };
  interaction: {
    formatDisplay: (value: string) => string;
    onPageChange: (page: number) => void;
    onPageSizeChange: (pageSize: ChatHistoryPageSize) => void;
    onSortChange: (sort: ChatSessionSort) => void;
    onNavigate: (event: MouseEvent<HTMLAnchorElement>, target: string) => void;
  };
};

export const HistoryResultContent = ({ data, interaction }: HistoryResultContentProps) => {
  const { t } = useTranslation();
  const { exportPersistedChatSession } = useChatExport();
  const { notify } = useNotificationActions();
  const [selectedSessionIds, setSelectedSessionIds] = useState<Set<SessionId>>(new Set());
  const [pendingDeleteSessionIds, setPendingDeleteSessionIds] = useState<SessionId[]>([]);
  const [exportTarget, setExportTarget] = useState<{ kind: "single"; sessionId: SessionId } | { kind: "bulk" } | null>(
    null,
  );
  const hasNoResults = data.sessions.length === 0;
  const selectionScope = `${data.page}:${data.pageSize}:${data.sort}`;
  const allVisibleSessionsSelected =
    data.sessions.length > 0 && data.sessions.every((session) => selectedSessionIds.has(session.id));

  useAdjustStateOnChange(selectionScope, () => {
    if (selectionScope) setSelectedSessionIds(new Set());
  });

  useAdjustStateOnChange(data.sessions, () => {
    const visibleSessionIds = new Set(data.sessions.map((session) => session.id));
    setSelectedSessionIds((current) => {
      const next = new Set([...current].filter((sessionId) => visibleSessionIds.has(sessionId)));
      return next.size === current.size ? current : next;
    });
  });

  const toggleSession = (sessionId: SessionId, checked: boolean) => {
    setSelectedSessionIds((current) => {
      const next = new Set(current);
      if (checked) next.add(sessionId);
      else next.delete(sessionId);
      return next;
    });
  };

  const toggleSelectAll = (checked: boolean) => {
    setSelectedSessionIds(checked ? new Set(data.sessions.map((session) => session.id)) : new Set());
  };

  const isExporting = exportTarget !== null;

  const handleExportSession = async (sessionId: SessionId) => {
    if (exportTarget !== null) return;
    setExportTarget({ kind: "single", sessionId });
    try {
      const skippedMediaCount = (await exportPersistedChatSession(sessionId)) ?? 0;
      notify({
        kind: "user-message",
        level: "success",
        source: "chat",
        message:
          skippedMediaCount > 0
            ? t("chat.sessions.exportSuccessWithSkippedMedia", { count: skippedMediaCount })
            : t("chat.sessions.exportSuccess"),
      });
    } catch (error) {
      console.error("Failed to export chat session:", error);
      notify({ kind: "user-message", level: "error", source: "chat", message: t("chat.sessions.exportError") });
    } finally {
      setExportTarget(null);
    }
  };

  const handleExportSelected = async () => {
    if (selectedSessionIds.size === 0 || exportTarget !== null) return;
    setExportTarget({ kind: "bulk" });
    try {
      const result = await chatSessionService.exportChatSessionsZip(Array.from(selectedSessionIds), "json");
      downloadBlob(result.blob, buildChatZipFilename(), "application/zip");
      notify({
        kind: "user-message",
        level: "success",
        source: "chat",
        message:
          result.skippedMediaCount > 0
            ? t("chat.sessions.exportSuccessWithSkippedMedia", { count: result.skippedMediaCount })
            : t("chat.sessions.exportSuccess"),
      });
    } catch (error) {
      console.error("Failed to export selected chat sessions:", error);
      notify({
        kind: "user-message",
        level: "error",
        source: "chat",
        message: isSelectionLimitError(error)
          ? t("chat.sessions.bulk.exportLimitError")
          : t("chat.sessions.exportError"),
      });
    } finally {
      setExportTarget(null);
    }
  };
  const sortLabels = {
    last_activity_desc: t("chat.sessions.sort.last_activity_desc"),
    last_activity_asc: t("chat.sessions.sort.last_activity_asc"),
    created_at_desc: t("chat.sessions.sort.created_at_desc"),
    created_at_asc: t("chat.sessions.sort.created_at_asc"),
    title_asc: t("chat.sessions.sort.title_asc"),
    title_desc: t("chat.sessions.sort.title_desc"),
  } satisfies Record<ChatSessionSort, string>;
  const sortControl = (
    <Select
      value={data.sort}
      onValueChange={(value) => {
        const parsed = zChatSessionSort.safeParse(value);
        if (parsed.success) interaction.onSortChange(parsed.data);
      }}
    >
      <SelectTrigger className="h-9 w-[min(12rem,42vw)]" aria-label={t("chat.sessions.sortLabel")}>
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        {SESSION_SORT_VALUES.map((value) => (
          <SelectItem key={value} value={value}>
            {sortLabels[value]}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
  const pageSizeControl = (
    <Select
      value={String(data.pageSize)}
      onValueChange={(value) => {
        const parsed = Number(value);
        if (isChatHistoryPageSize(parsed)) {
          interaction.onPageSizeChange(parsed);
        }
      }}
    >
      <SelectTrigger className="h-9 w-[min(7rem,28vw)]" aria-label={t("chat.sessions.pageSizeLabel")}>
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        {CHAT_HISTORY_PAGE_SIZE_OPTIONS.map((value) => (
          <SelectItem key={value} value={String(value)}>
            {t("chat.sessions.pageSizeOption", { count: value })}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
  const renderPagination = () => (
    <PaginationControls
      totalPages={data.totalPages}
      page={data.page}
      isDisabled={data.isFetching}
      totalCount={data.totalCount}
      onChange={interaction.onPageChange}
      afterControls={
        <>
          {pageSizeControl}
          {sortControl}
        </>
      }
      labels={{
        resultsCount: (count) => t("chat.sessions.resultCount", { count }),
        pageNumber: (currentPage) => t("chat.sessions.pagination.pageNumber", { page: currentPage }),
        ellipsis: t("chat.sessions.pagination.morePages"),
        first: t("chat.sessions.pagination.first"),
        previous: t("chat.sessions.pagination.previous"),
        next: t("chat.sessions.pagination.next"),
        last: t("chat.sessions.pagination.last"),
      }}
    />
  );

  return (
    <>
      {hasNoResults ? (
        <PageState variant="empty" className="min-h-52 flex-col gap-3">
          <MessageSquare className="h-10 w-10" aria-hidden="true" />
          <p>{t("chat.sessions.noSessions")}</p>
          <Button asChild>
            <Link to={ROUTES.CHAT} onClick={(event) => interaction.onNavigate(event, ROUTES.CHAT)}>
              {t("chat.actions.newChat")}
            </Link>
          </Button>
        </PageState>
      ) : (
        <div data-testid="history-pagination" className="space-y-4">
          {renderPagination()}
          <ChatHistorySessionCollection
            data={{
              sessions: data.sessions,
              allSessionsSelected: allVisibleSessionsSelected,
              selectedSessionCount: selectedSessionIds.size,
              selectedSessionIds,
              isExporting,
              exportingSessionId: exportTarget?.kind === "single" ? exportTarget.sessionId : null,
            }}
            interaction={{
              formatDisplay: interaction.formatDisplay,
              onNavigate: interaction.onNavigate,
              onToggleSession: toggleSession,
              onToggleSelectAll: toggleSelectAll,
              onDeleteSelected: () => setPendingDeleteSessionIds(Array.from(selectedSessionIds)),
              onExportSelected: () => void handleExportSelected(),
              onClearSelection: () => setSelectedSessionIds(new Set()),
              onExportSession: (sessionId) => void handleExportSession(sessionId),
            }}
          />
          {renderPagination()}
          <DeleteSessionsDialog
            open={pendingDeleteSessionIds.length > 0}
            onOpenChange={(open) => {
              if (!open) setPendingDeleteSessionIds([]);
            }}
            sessionIds={pendingDeleteSessionIds}
            onDeleted={() => {
              setPendingDeleteSessionIds([]);
              setSelectedSessionIds(new Set());
            }}
          />
        </div>
      )}
      {data.isFetching && data.sessions.length > 0 && (
        <p className="text-center text-xs text-muted-foreground" aria-live="polite">
          {t("chat.sessions.loading")}
        </p>
      )}
    </>
  );
};
