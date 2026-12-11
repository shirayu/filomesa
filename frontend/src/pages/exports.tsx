import { Archive, Ban, ImportIcon, RefreshCw, Trash2, TriangleAlert } from "lucide-react";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { InlineNotice, PageSection, PageState } from "@/components/layout/body";
import { ListPageTemplate, PageTemplateSection } from "@/components/layout/page-templates";
import { Button } from "@/components/ui/button";
import { IntentAlertDialog } from "@/components/ui/intent-alert-dialog";
import { PaginationControls } from "@/components/ui/pagination-controls";
import { Table, TableBody, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { getRouteDisplayIcon, getRouteDisplayTone } from "@/constants/route-meta";
import { ROUTES } from "@/constants/routes.gen";
import { type ExportDialogState, ExportJobTableBody, isPartialExport } from "@/features/chat/export-all/ExportJobTable";
import { useExportJobs } from "@/features/chat/export-all/useExportJobs";
import { useNotificationActions } from "@/hooks/useNotifications";
import { usePageTitle } from "@/hooks/usePageTitle";
import { useDateTime } from "@/lib/datetime";
import type { ExportJobId } from "@/types/semantic-types.gen";

export const ExportsPage = () => {
  const { t } = useTranslation();
  const { notify } = useNotificationActions();
  const { formatDisplay } = useDateTime();
  const exportsQuery = useExportJobs();
  const [dialog, setDialog] = useState<ExportDialogState>(null);
  const ExportsIcon = getRouteDisplayIcon(ROUTES.EXPORTS);
  const exportsTone = getRouteDisplayTone(ROUTES.EXPORTS);

  usePageTitle("Export");

  const notifyError = (message: string) => {
    notify({ kind: "user-message", level: "error", source: "chat", message });
  };
  const handleCreate = async () => {
    try {
      await exportsQuery.create();
      notify({ kind: "user-message", level: "success", source: "chat", message: t("exports.started") });
    } catch {
      notifyError(t("exports.createError"));
    }
  };
  const handleDownload = async (jobId: ExportJobId) => {
    try {
      await exportsQuery.download(jobId);
      notify({ kind: "user-message", level: "success", source: "chat", message: t("exports.downloaded") });
    } catch {
      notifyError(t("exports.downloadError"));
      void exportsQuery.refetch();
    }
  };
  const handleCancel = async (jobId: ExportJobId) => {
    try {
      await exportsQuery.cancel(jobId);
      setDialog(null);
      notify({ kind: "user-message", level: "success", source: "chat", message: t("exports.cancelRequested") });
    } catch {
      notifyError(t("exports.cancelError"));
      void exportsQuery.refetch();
    }
  };
  const handleDelete = async (jobId: ExportJobId) => {
    try {
      await exportsQuery.remove(jobId);
      setDialog(null);
      notify({ kind: "user-message", level: "success", source: "chat", message: t("exports.deleted") });
    } catch {
      notifyError(t("exports.deleteError"));
      void exportsQuery.refetch();
    }
  };
  const refreshButton = (
    <Button
      type="button"
      variant="ghost"
      size="icon-sm"
      onClick={() => void exportsQuery.refetch()}
      disabled={exportsQuery.isFetching}
      aria-label={t("common.actions.refresh")}
      title={t("common.actions.refresh")}
    >
      <RefreshCw className={`h-4 w-4 ${exportsQuery.isFetching ? "animate-spin" : ""}`} />
    </Button>
  );
  const renderPagination = (includeRefresh: boolean) =>
    exportsQuery.totalCount > 0 ? (
      <PaginationControls
        totalPages={exportsQuery.totalPages}
        page={exportsQuery.page}
        isDisabled={exportsQuery.isFetching}
        totalCount={exportsQuery.totalCount}
        onChange={exportsQuery.onPageChange}
        afterControls={includeRefresh ? refreshButton : undefined}
        labels={{
          resultsCount: (count) => t("exports.resultCount", { count }),
          pageNumber: (page) => t("exports.pagination.pageNumber", { page }),
          ellipsis: t("exports.pagination.morePages"),
          first: t("exports.pagination.first"),
          previous: t("exports.pagination.previous"),
          next: t("exports.pagination.next"),
          last: t("exports.pagination.last"),
        }}
      />
    ) : null;

  return (
    <ListPageTemplate
      header={{
        title: t("exports.title"),
        icon: ExportsIcon,
        iconClassName: exportsTone.icon,
        iconSurfaceClassName: exportsTone.surface,
      }}
      actions={
        <Button asChild variant="outline">
          <Link to={ROUTES.CHAT_IMPORT}>
            <ImportIcon className="mr-2 h-4 w-4" />
            {t("navigation.chatImport")}
          </Link>
        </Button>
      }
    >
      <PageTemplateSection>
        <PageSection contentClassName="space-y-4">
          <div className="flex flex-col gap-3 border-b border-border/60 pb-4 sm:flex-row sm:items-center sm:justify-between">
            <Button type="button" onClick={() => void handleCreate()} disabled={exportsQuery.isCreating}>
              <Archive className="mr-2 h-4 w-4" />
              {t("exports.exportAll")}
            </Button>
          </div>
          {exportsQuery.jobs.some(isPartialExport) ? (
            <InlineNotice variant="warning" icon={TriangleAlert}>
              {t("exports.partialPageWarning")}
            </InlineNotice>
          ) : null}
          {renderPagination(true)}
          {exportsQuery.totalCount === 0 ? <div className="flex justify-end">{refreshButton}</div> : null}
          <Table responsiveMode="scroll" aria-label={t("exports.tableLabel")}>
            <TableHeader>
              <TableRow>
                <TableHead>{t("exports.columns.created")}</TableHead>
                <TableHead>{t("exports.columns.completed")}</TableHead>
                <TableHead>{t("exports.columns.expires")}</TableHead>
                <TableHead>{t("exports.columns.remaining")}</TableHead>
                <TableHead>{t("exports.columns.issue")}</TableHead>
                <TableHead className="text-right">{t("exports.columns.actions")}</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              <ExportJobTableBody
                jobs={exportsQuery.jobs}
                state={{
                  isLoading: exportsQuery.isLoading,
                  error: exportsQuery.error,
                  isCreating: exportsQuery.isCreating,
                  cancellingJobId: exportsQuery.cancellingJobId,
                  deletingJobId: exportsQuery.deletingJobId,
                }}
                formatDisplay={formatDisplay}
                actions={{
                  onCancel: (job) => setDialog({ kind: "cancel", job }),
                  onDelete: (job) => setDialog({ kind: "delete", job }),
                  onDownload: (jobId) => void handleDownload(jobId),
                  onExportAgain: () => void handleCreate(),
                  onRefresh: () => void exportsQuery.refetch(),
                }}
                t={t}
              />
            </TableBody>
          </Table>
          {renderPagination(false)}
          {exportsQuery.isFetching && !exportsQuery.isLoading ? (
            <PageState variant="loading" className="min-h-0 justify-start text-xs">
              {t("exports.refreshing")}
            </PageState>
          ) : null}
        </PageSection>
      </PageTemplateSection>
      <ExportJobConfirmationDialog
        dialog={dialog}
        cancellingJobId={exportsQuery.cancellingJobId}
        deletingJobId={exportsQuery.deletingJobId}
        onClose={() => setDialog(null)}
        onCancel={(jobId) => void handleCancel(jobId)}
        onDelete={(jobId) => void handleDelete(jobId)}
        t={t}
      />
    </ListPageTemplate>
  );
};

type ExportJobConfirmationDialogProps = {
  dialog: ExportDialogState;
  cancellingJobId: ExportJobId | null;
  deletingJobId: ExportJobId | null;
  onClose: () => void;
  onCancel: (jobId: ExportJobId) => void;
  onDelete: (jobId: ExportJobId) => void;
  t: (key: string) => string;
};

const ExportJobConfirmationDialog = ({
  dialog,
  cancellingJobId,
  deletingJobId,
  onClose,
  onCancel,
  onDelete,
  t,
}: ExportJobConfirmationDialogProps) => {
  if (!dialog) return null;
  if (dialog.kind === "delete") {
    const jobId = dialog.job.job_id;
    return (
      <IntentAlertDialog
        state={{ open: true, onOpenChange: (open) => !open && onClose() }}
        content={{
          intent: "destructive",
          icon: Trash2,
          title: t("exports.deleteTitle"),
          description: t("exports.deleteDescription"),
          cancelLabel: t("common.actions.cancel"),
        }}
        actions={{
          primary: {
            label: t("exports.delete"),
            loadingLabel: t("common.states.deleting"),
            loading: deletingJobId === jobId,
            variant: "destructive",
            icon: Trash2,
            onClick: () => onDelete(jobId),
          },
        }}
      />
    );
  }
  const jobId = dialog.job.job_id;
  return (
    <IntentAlertDialog
      state={{ open: true, onOpenChange: (open) => !open && onClose() }}
      content={{
        intent: "warning",
        icon: Ban,
        title: t("exports.cancelTitle"),
        description: t("exports.cancelDescription"),
        cancelLabel: t("common.actions.cancel"),
      }}
      actions={{
        primary: {
          label: t("exports.cancel"),
          loadingLabel: t("exports.cancelPending"),
          loading: cancellingJobId === jobId,
          variant: "destructive",
          icon: Ban,
          onClick: () => onCancel(jobId),
        },
      }}
    />
  );
};
