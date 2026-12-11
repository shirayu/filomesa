import { useTranslation } from "react-i18next";
import { PageSection } from "@/components/layout/body";
import { Badge } from "@/components/ui/badge";
import type { AdminMediaOperationResponse } from "@/types/api/types.gen";
import { formatBytes } from "@/utils/formatBytes";

interface AdminMediaOperationProps {
  result: AdminMediaOperationResponse;
}

const STATUS_VARIANT: Record<string, "default" | "secondary" | "destructive" | "outline"> = {
  deleted: "default",
  would_delete: "default",
  skipped: "secondary",
  would_skip: "secondary",
  protected: "outline",
  failed: "destructive",
};

export function AdminMediaOperationResultSection({ result }: AdminMediaOperationProps) {
  const { t } = useTranslation();

  return (
    <PageSection
      header={{
        title: result.dry_run
          ? t("admin.media.operationResult.dryRunTitle")
          : t("admin.media.operationResult.executedTitle"),
      }}
      contentClassName="space-y-3"
    >
      <div className="flex flex-wrap gap-4 text-sm">
        <span>{t("admin.media.operationResult.matched", { count: result.matched_count })}</span>
        <span>{t("admin.media.operationResult.deleted", { count: result.deleted_count })}</span>
        <span>{t("admin.media.operationResult.skipped", { count: result.skipped_count })}</span>
        <span>{t("admin.media.operationResult.failed", { count: result.failed_count })}</span>
        <span>{t("admin.media.operationResult.totalSize", { size: formatBytes(result.total_size_bytes) })}</span>
      </div>
      <ul className="space-y-1 text-sm">
        {result.items.map((item, index) => (
          <li key={item.media_asset_id ?? item.orphan_candidate_id ?? index} className="flex items-center gap-2">
            <Badge variant={STATUS_VARIANT[item.status] ?? "outline"}>{item.status}</Badge>
            <span className="text-muted-foreground">{item.message ?? "-"}</span>
          </li>
        ))}
      </ul>
    </PageSection>
  );
}
