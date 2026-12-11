import { Loader2 } from "lucide-react";
import { useTranslation } from "react-i18next";
import { TableStateRow } from "@/components/layout/body";
import { Badge } from "@/components/ui/badge";
import { StickyTableHeader, Table, TableBody, TableCell, TableHead, TableRow } from "@/components/ui/table";
import type { AdminMediaScanRunResponse, AdminMediaScanRunStatus } from "@/types/api/types.gen";

interface AdminMediaScanRunTableProps {
  items: AdminMediaScanRunResponse[];
  isLoading: boolean;
  error: unknown;
  formatDisplay: (value: string) => string;
}

const STATUS_VARIANT: Record<AdminMediaScanRunStatus, "default" | "secondary" | "destructive" | "outline"> = {
  queued: "outline",
  running: "secondary",
  completed: "default",
  failed: "destructive",
  cancelled: "outline",
};

function AdminMediaScanRunSummaryCell({ run }: { run: AdminMediaScanRunResponse }) {
  const { t } = useTranslation();

  if (run.summary) {
    return (
      <span className="text-sm text-muted-foreground">
        {t("admin.media.scan.summaryLine", {
          scanned: run.summary.scanned_count,
          orphaned: run.summary.orphaned_storage_count,
          missing: run.summary.missing_storage_count,
        })}
      </span>
    );
  }
  if (run.error_message) {
    return <span className="text-sm text-destructive">{run.error_message}</span>;
  }
  return <>-</>;
}

function AdminMediaScanRunRow({
  run,
  formatDisplay,
}: {
  run: AdminMediaScanRunResponse;
  formatDisplay: (value: string) => string;
}) {
  return (
    <TableRow>
      <TableCell>
        <Badge variant={STATUS_VARIANT[run.status]}>{run.status}</Badge>
      </TableCell>
      <TableCell className="min-w-0 break-words">
        <AdminMediaScanRunSummaryCell run={run} />
      </TableCell>
      <TableCell>{formatDisplay(run.created_at)}</TableCell>
      <TableCell>{run.completed_at ? formatDisplay(run.completed_at) : "-"}</TableCell>
    </TableRow>
  );
}

export function AdminMediaScanRunTable({ items, isLoading, error, formatDisplay }: AdminMediaScanRunTableProps) {
  const { t } = useTranslation();

  return (
    <div className="rounded-md border border-border">
      <Table responsiveMode="fit" stickyHeader>
        <StickyTableHeader>
          <TableRow>
            <TableHead>{t("admin.media.scan.columns.status")}</TableHead>
            <TableHead>{t("admin.media.scan.columns.summary")}</TableHead>
            <TableHead>{t("admin.media.scan.columns.createdAt")}</TableHead>
            <TableHead>{t("admin.media.scan.columns.completedAt")}</TableHead>
          </TableRow>
        </StickyTableHeader>
        <TableBody>
          {isLoading ? (
            <TableStateRow colSpan={4} variant="loading">
              <Loader2 className="mx-auto h-6 w-6 animate-spin" />
            </TableStateRow>
          ) : error ? (
            <TableStateRow colSpan={4} variant="error">
              {t("admin.media.scan.loadError")}
            </TableStateRow>
          ) : items.length === 0 ? (
            <TableStateRow colSpan={4} variant="empty">
              {t("admin.media.scan.empty")}
            </TableStateRow>
          ) : (
            items.map((run) => <AdminMediaScanRunRow key={run.scan_run_id} run={run} formatDisplay={formatDisplay} />)
          )}
        </TableBody>
      </Table>
    </div>
  );
}
