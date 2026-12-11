import { Loader2 } from "lucide-react";
import { useTranslation } from "react-i18next";
import { TableStateRow } from "@/components/layout/body";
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
import type { AdminMediaOrphanItem } from "@/types/api/types.gen";
import type { OrphanCandidateId } from "@/types/semantic-types.gen";
import { formatBytes } from "@/utils/formatBytes";

interface AdminMediaOrphanTableProps {
  items: AdminMediaOrphanItem[];
  isLoading: boolean;
  error: unknown;
  formatDisplay: (value: string) => string;
  selectedIds: Set<OrphanCandidateId>;
  onToggleSelected: (item: AdminMediaOrphanItem) => void;
  onToggleSelectAll: () => void;
}

export function AdminMediaOrphanTable({
  items,
  isLoading,
  error,
  formatDisplay,
  selectedIds,
  onToggleSelected,
  onToggleSelectAll,
}: AdminMediaOrphanTableProps) {
  const { t } = useTranslation();
  const allSelected = items.length > 0 && items.every((item) => selectedIds.has(item.orphan_candidate_id));

  return (
    <div className="rounded-md border border-border">
      <Table responsiveMode="scroll">
        <TableHeader>
          <TableRow>
            <TableHead className="w-10">
              <Checkbox
                checked={allSelected}
                onCheckedChange={onToggleSelectAll}
                aria-label={t("admin.media.orphans.selectAll")}
              />
            </TableHead>
            <TableHead>{t("admin.media.orphans.columns.owner")}</TableHead>
            <TableHead>{t("admin.media.orphans.columns.storageKey")}</TableHead>
            <TableHead>{t("admin.media.orphans.columns.size")}</TableHead>
            <TableHead>{t("admin.media.orphans.columns.lastModified")}</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {isLoading ? (
            <TableStateRow colSpan={5} variant="loading">
              <Loader2 className="mx-auto h-6 w-6 animate-spin" />
            </TableStateRow>
          ) : error ? (
            <TableStateRow colSpan={5} variant="error">
              {t("admin.media.orphans.loadError")}
            </TableStateRow>
          ) : items.length === 0 ? (
            <TableStateRow colSpan={5} variant="empty">
              {t("admin.media.orphans.empty")}
            </TableStateRow>
          ) : (
            items.map((item) => (
              <SelectableTableRow
                key={item.orphan_candidate_id}
                selected={selectedIds.has(item.orphan_candidate_id)}
                onSelect={() => onToggleSelected(item)}
              >
                <TableCell>
                  <Checkbox
                    checked={selectedIds.has(item.orphan_candidate_id)}
                    onCheckedChange={() => onToggleSelected(item)}
                    aria-label={t("admin.media.orphans.selectRow")}
                  />
                </TableCell>
                <TableCell className="break-all font-mono text-xs">{item.owner_user_id ?? "-"}</TableCell>
                <TableCell className="font-mono text-xs">
                  {item.storage_key.key_prefix}…{item.storage_key.key_suffix}
                </TableCell>
                <TableCell>{formatBytes(item.size_bytes)}</TableCell>
                <TableCell>{formatDisplay(item.last_modified)}</TableCell>
              </SelectableTableRow>
            ))
          )}
        </TableBody>
      </Table>
    </div>
  );
}
