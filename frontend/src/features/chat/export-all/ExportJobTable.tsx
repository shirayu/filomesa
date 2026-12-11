import type { TFunction } from "i18next";
import { Ban, Clock3, Download, RotateCcw } from "lucide-react";
import { useEffect, useState } from "react";
import { InlineNotice, TableStateRow } from "@/components/layout/body";
import { Button } from "@/components/ui/button";
import { DeleteTriggerButton } from "@/components/ui/delete-trigger-button";
import { SurfaceIconButton } from "@/components/ui/surface-icon-button";
import { TableCell, TableRow } from "@/components/ui/table";
import { MINUTES_PER_DAY, MINUTES_PER_HOUR, MS_PER_MINUTE } from "@/constants/time";
import type { ExportJobStatusResponse } from "@/types/api/types.gen";
import type { ExportJobId } from "@/types/semantic-types.gen";
import { isActiveExportStatus } from "./useExportJobs";

export type ExportDialogState = { kind: "cancel" | "delete"; job: ExportJobStatusResponse } | null;

export const isPartialExport = (job: ExportJobStatusResponse) => job.status === "done" && job.error !== null;

const getIssueLabel = (error: ExportJobStatusResponse["error"], t: TFunction) => {
  switch (error) {
    case "processing_failed":
      return t("exports.outcomes.processing_failed");
    case "shutdown_interrupted":
      return t("exports.outcomes.shutdown_interrupted");
    case "total_size_limit_reached":
      return t("exports.outcomes.total_size_limit_reached");
    default:
      return "-";
  }
};

type ExportJobActions = {
  onCancel: (job: ExportJobStatusResponse) => void;
  onDelete: (job: ExportJobStatusResponse) => void;
  onDownload: (jobId: ExportJobId) => void;
  onExportAgain: () => void;
};

type ExportJobRowProps = {
  job: ExportJobStatusResponse;
  state: { isCancelling: boolean; isDeleting: boolean; isCreating: boolean };
  formatDisplay: (value: string) => string;
  actions: ExportJobActions;
  t: TFunction;
};

type ExportJobRowActionProps = {
  job: ExportJobStatusResponse;
  state: ExportJobRowProps["state"];
  actions: ExportJobActions;
  t: TFunction;
};

const ExportJobRowActions = ({ job, state, actions, t }: ExportJobRowActionProps) => {
  if (isActiveExportStatus(job.status)) {
    const label = job.status === "cancel_requested" ? t("exports.cancelPending") : t("exports.cancel");
    return (
      <SurfaceIconButton
        type="button"
        size="icon-sm"
        disabled={job.status === "cancel_requested" || state.isCancelling}
        onClick={() => actions.onCancel(job)}
        aria-label={label}
        title={label}
      >
        <Ban className="h-4 w-4" />
      </SurfaceIconButton>
    );
  }

  const primaryAction =
    job.status === "done" ? (
      <SurfaceIconButton
        type="button"
        size="icon-sm"
        onClick={() => actions.onDownload(job.job_id)}
        aria-label={t("exports.download")}
        title={t("exports.download")}
      >
        <Download className="h-4 w-4" />
      </SurfaceIconButton>
    ) : (
      <SurfaceIconButton
        type="button"
        size="icon-sm"
        onClick={actions.onExportAgain}
        disabled={state.isCreating}
        aria-label={t("exports.exportAgain")}
        title={t("exports.exportAgain")}
      >
        <RotateCcw className="h-4 w-4" />
      </SurfaceIconButton>
    );

  return (
    <div className="flex flex-wrap justify-end gap-2">
      {primaryAction}
      <DeleteTriggerButton
        type="button"
        size="icon-sm"
        disabled={state.isDeleting}
        onClick={() => actions.onDelete(job)}
        aria-label={t("exports.delete")}
        title={t("exports.delete")}
      />
    </div>
  );
};

type ExportJobExpirationCellsProps = {
  expiresAt: string | null;
  formatDisplay: ExportJobRowProps["formatDisplay"];
  t: TFunction;
};

const ExportJobExpirationCells = ({ expiresAt, formatDisplay, t }: ExportJobExpirationCellsProps) => {
  const [now, setNow] = useState(() => Date.now());

  useEffect(() => {
    if (!expiresAt) return;
    const interval = window.setInterval(() => setNow(Date.now()), MS_PER_MINUTE);
    return () => window.clearInterval(interval);
  }, [expiresAt]);

  if (!expiresAt) {
    return (
      <>
        <TableCell className="whitespace-nowrap text-sm">-</TableCell>
        <TableCell className="whitespace-nowrap text-sm">-</TableCell>
      </>
    );
  }

  const remainingMinutes = Math.ceil((Date.parse(expiresAt) - now) / MS_PER_MINUTE);
  const remainingTime =
    remainingMinutes <= 0
      ? t("exports.metadata.expired")
      : t("exports.metadata.remaining", {
          days: Math.floor(remainingMinutes / MINUTES_PER_DAY),
          hours: Math.floor((remainingMinutes % MINUTES_PER_DAY) / MINUTES_PER_HOUR),
          minutes: remainingMinutes % MINUTES_PER_HOUR,
        });

  return (
    <>
      <TableCell className="whitespace-nowrap text-sm">{formatDisplay(expiresAt)}</TableCell>
      <TableCell className="whitespace-nowrap text-sm">
        <div
          className={`flex items-center gap-1 ${remainingMinutes <= 0 ? "text-destructive" : "text-muted-foreground"}`}
        >
          <Clock3 className="h-3 w-3" aria-hidden="true" />
          {remainingTime}
        </div>
      </TableCell>
    </>
  );
};

const ExportJobRow = ({ job, state, formatDisplay, actions, t }: ExportJobRowProps) => {
  return (
    <TableRow data-testid="export-job-row">
      <TableCell className="whitespace-nowrap text-sm">{formatDisplay(job.created_at)}</TableCell>
      <TableCell className="whitespace-nowrap text-sm">
        {job.completed_at ? formatDisplay(job.completed_at) : "-"}
      </TableCell>
      <ExportJobExpirationCells expiresAt={job.expires_at} formatDisplay={formatDisplay} t={t} />
      <TableCell className={`min-w-36 text-sm ${job.error ? "text-destructive" : "text-muted-foreground"}`}>
        {getIssueLabel(job.error, t)}
        {isPartialExport(job) ? (
          <InlineNotice variant="warning" density="compact" className="mt-2">
            {t("exports.partialWarning")}
          </InlineNotice>
        ) : null}
      </TableCell>
      <TableCell className="whitespace-nowrap text-right">
        <ExportJobRowActions job={job} state={state} actions={actions} t={t} />
      </TableCell>
    </TableRow>
  );
};

type ExportJobTableBodyProps = {
  jobs: ExportJobStatusResponse[];
  state: {
    isLoading: boolean;
    error: unknown;
    isCreating: boolean;
    cancellingJobId: ExportJobId | null;
    deletingJobId: ExportJobId | null;
  };
  formatDisplay: (value: string) => string;
  actions: {
    onCancel: (job: ExportJobStatusResponse) => void;
    onDelete: (job: ExportJobStatusResponse) => void;
    onDownload: (jobId: ExportJobId) => void;
    onExportAgain: () => void;
    onRefresh: () => void;
  };
  t: TFunction;
};

export const ExportJobTableBody = ({ jobs, state, formatDisplay, actions, t }: ExportJobTableBodyProps) => {
  if (state.isLoading) {
    return (
      <TableStateRow colSpan={6} variant="loading">
        {t("exports.loading")}
      </TableStateRow>
    );
  }
  if (state.error) {
    return (
      <TableStateRow colSpan={6} variant="error">
        <div className="flex flex-col items-center gap-3">
          <span>{t("exports.loadError")}</span>
          <Button type="button" variant="outline" onClick={actions.onRefresh}>
            {t("common.actions.retry")}
          </Button>
        </div>
      </TableStateRow>
    );
  }
  if (jobs.length === 0) {
    return (
      <TableStateRow colSpan={6} variant="empty">
        {t("exports.empty")}
      </TableStateRow>
    );
  }
  return jobs.map((job) => (
    <ExportJobRow
      key={job.job_id}
      job={job}
      state={{
        isCancelling: state.cancellingJobId === job.job_id,
        isDeleting: state.deletingJobId === job.job_id,
        isCreating: state.isCreating,
      }}
      formatDisplay={formatDisplay}
      actions={actions}
      t={t}
    />
  ));
};
