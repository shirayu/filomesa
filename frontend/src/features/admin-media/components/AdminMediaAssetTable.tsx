import { Loader2 } from "lucide-react";
import { useTranslation } from "react-i18next";
import { TableStateRow } from "@/components/layout/body";
import { Badge } from "@/components/ui/badge";
import { Checkbox } from "@/components/ui/checkbox";
import {
  SelectableTableRow,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { AdminMediaAssetItem, AdminMediaCleanupStatus } from "@/types/api/types.gen";
import type { MediaAssetId } from "@/types/semantic-types.gen";
import { formatBytes } from "@/utils/formatBytes";

interface AdminMediaAssetTableProps {
  items: AdminMediaAssetItem[];
  isLoading: boolean;
  error: unknown;
  formatDisplay: (value: string) => string;
  selectedIds: Set<MediaAssetId>;
  onToggleSelected: (item: AdminMediaAssetItem) => void;
  onToggleSelectAll: () => void;
}

const CLEANUP_STATUS_BADGE_VARIANT: Record<
  AdminMediaCleanupStatus,
  "default" | "secondary" | "outline" | "destructive"
> = {
  not_scheduled: "outline",
  waiting: "secondary",
  blocked: "destructive",
  eligible: "default",
  deleting: "secondary",
};

interface AdminMediaAssetRowProps {
  item: AdminMediaAssetItem;
  selected: boolean;
  formatDisplay: (value: string) => string;
  onToggleSelected: (item: AdminMediaAssetItem) => void;
}

function AdminMediaAssetRow({ item, selected, formatDisplay, onToggleSelected }: AdminMediaAssetRowProps) {
  const { t } = useTranslation();
  return (
    <SelectableTableRow selected={selected} onSelect={() => onToggleSelected(item)}>
      <TableCell>
        <Checkbox
          checked={selected}
          onCheckedChange={() => onToggleSelected(item)}
          aria-label={t("admin.media.assets.selectRow")}
        />
      </TableCell>
      <TableCell className="break-all font-mono text-xs">{item.owner_user_id}</TableCell>
      <TableCell>
        <Badge variant={item.state === "quarantined" ? "destructive" : "secondary"}>{item.state}</Badge>
      </TableCell>
      <TableCell>
        <Badge variant={item.reference_status === "in_use" ? "default" : "outline"}>{item.reference_status}</Badge>
      </TableCell>
      <TableCell className="break-words">{item.original_filename ?? "-"}</TableCell>
      <TableCell>{formatBytes(item.stored_size_bytes)}</TableCell>
      <TableCell>{formatDisplay(item.created_at)}</TableCell>
      <TableCell>
        <Badge variant={CLEANUP_STATUS_BADGE_VARIANT[item.cleanup_status]}>
          {t(`admin.media.assets.cleanupStatusOptions.${item.cleanup_status}`)}
        </Badge>
      </TableCell>
      <TableCell>{item.unreferenced_since ? formatDisplay(item.unreferenced_since) : "-"}</TableCell>
      <TableCell>{item.cleanup_eligible_at ? formatDisplay(item.cleanup_eligible_at) : "-"}</TableCell>
      <TableCell>{item.cleanup_retry_at ? formatDisplay(item.cleanup_retry_at) : "-"}</TableCell>
    </SelectableTableRow>
  );
}

export function AdminMediaAssetTable({
  items,
  isLoading,
  error,
  formatDisplay,
  selectedIds,
  onToggleSelected,
  onToggleSelectAll,
}: AdminMediaAssetTableProps) {
  const { t } = useTranslation();
  const allSelected = items.length > 0 && items.every((item) => selectedIds.has(item.media_asset_id));

  return (
    <div className="rounded-md border border-border">
      <Table responsiveMode="scroll">
        <TableHeader>
          <TableRow>
            <TableHead className="w-10">
              <Checkbox
                checked={allSelected}
                onCheckedChange={onToggleSelectAll}
                aria-label={t("admin.media.assets.selectAll")}
              />
            </TableHead>
            <TableHead>{t("admin.media.assets.columns.owner")}</TableHead>
            <TableHead>{t("admin.media.assets.columns.state")}</TableHead>
            <TableHead>{t("admin.media.assets.columns.referenceStatus")}</TableHead>
            <TableHead>{t("admin.media.assets.columns.filename")}</TableHead>
            <TableHead>{t("admin.media.assets.columns.size")}</TableHead>
            <TableHead>{t("admin.media.assets.columns.createdAt")}</TableHead>
            <TableHead>{t("admin.media.assets.columns.cleanupStatus")}</TableHead>
            <TableHead>{t("admin.media.assets.columns.unreferencedSince")}</TableHead>
            <TableHead>{t("admin.media.assets.columns.cleanupEligibleAt")}</TableHead>
            <TableHead>{t("admin.media.assets.columns.cleanupRetryAt")}</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {isLoading ? (
            <TableStateRow colSpan={11} variant="loading">
              <Loader2 className="mx-auto h-6 w-6 animate-spin" />
            </TableStateRow>
          ) : error ? (
            <TableStateRow colSpan={11} variant="error">
              {t("admin.media.assets.loadError")}
            </TableStateRow>
          ) : items.length === 0 ? (
            <TableStateRow colSpan={11} variant="empty">
              {t("admin.media.assets.empty")}
            </TableStateRow>
          ) : (
            items.map((item) => (
              <AdminMediaAssetRow
                key={item.media_asset_id}
                item={item}
                selected={selectedIds.has(item.media_asset_id)}
                formatDisplay={formatDisplay}
                onToggleSelected={onToggleSelected}
              />
            ))
          )}
        </TableBody>
      </Table>
    </div>
  );
}
