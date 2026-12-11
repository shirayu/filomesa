import { useState } from "react";
import { useTranslation } from "react-i18next";
import { PageSection } from "@/components/layout/body";
import { PageTemplateSection } from "@/components/layout/page-templates";
import { Button } from "@/components/ui/button";
import { type EnumFilterOption, EnumFilterSelect } from "@/components/ui/enum-filter-select";
import { AdminMediaAssetTable } from "@/features/admin-media/components/AdminMediaAssetTable";
import { AdminMediaConfirmDialog } from "@/features/admin-media/components/AdminMediaConfirmDialog";
import { AdminMediaOperationResultSection } from "@/features/admin-media/components/AdminMediaOperationResultSection";
import { AdminMediaPageTemplate } from "@/features/admin-media/components/AdminMediaPageTemplate";
import {
  useAdminMediaAssets,
  useDeleteAdminMediaAssets,
  useRetryAdminMediaDeletingAssets,
} from "@/features/admin-media/hooks/useAdminMediaAssets";
import type { AdminMediaConfirmAction } from "@/features/admin-media/types/adminMediaActions";
import { usePageTitle } from "@/hooks/usePageTitle";
import { useDateTime } from "@/lib/datetime";
import type { AdminMediaAssetItem, AdminMediaCleanupStatus, AdminMediaOperationResponse } from "@/types/api/types.gen";
import { zAdminMediaCleanupStatus } from "@/types/api/zod.gen";
import type { MediaAssetId } from "@/types/semantic-types.gen";

const CLEANUP_STATUS_FILTER_ALL = "all" as const;
type CleanupStatusFilterValue = AdminMediaCleanupStatus | typeof CLEANUP_STATUS_FILTER_ALL;

export const AdminMediaActivePage = () => {
  const { t } = useTranslation();
  usePageTitle(t("admin.media.title"));
  const { formatDisplay } = useDateTime();
  const [cursor, setCursor] = useState<string | null>(null);
  const [cleanupStatusFilter, setCleanupStatusFilter] = useState<CleanupStatusFilterValue>(CLEANUP_STATUS_FILTER_ALL);
  const [selectedIds, setSelectedIds] = useState<Set<MediaAssetId>>(new Set());
  const [confirmAction, setConfirmAction] = useState<AdminMediaConfirmAction | null>(null);
  const [dryRunResult, setDryRunResult] = useState<AdminMediaOperationResponse | null>(null);
  const [lastResult, setLastResult] = useState<AdminMediaOperationResponse | null>(null);

  const cleanupStatusFilterOptions: EnumFilterOption<CleanupStatusFilterValue>[] = [
    { value: CLEANUP_STATUS_FILTER_ALL, label: t("admin.media.assets.cleanupStatusOptions.all") },
    ...zAdminMediaCleanupStatus.options.map((status) => ({
      value: status,
      label: t(`admin.media.assets.cleanupStatusOptions.${status}`),
    })),
  ];

  const { data, isLoading, error } = useAdminMediaAssets({
    cursor,
    cleanupStatus: cleanupStatusFilter === CLEANUP_STATUS_FILTER_ALL ? null : cleanupStatusFilter,
  });
  const deleteAssets = useDeleteAdminMediaAssets();
  const retryDeleting = useRetryAdminMediaDeletingAssets();

  const items = data?.items ?? [];
  const selectedItems = items.filter((item) => selectedIds.has(item.media_asset_id));

  const activeMutation =
    confirmAction?.kind === "retryDeleting"
      ? retryDeleting
      : confirmAction?.kind === "deleteAssets"
        ? deleteAssets
        : null;

  const toggleSelected = (item: AdminMediaAssetItem) => {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(item.media_asset_id)) {
        next.delete(item.media_asset_id);
      } else {
        next.add(item.media_asset_id);
      }
      return next;
    });
  };

  const toggleSelectAll = () => {
    setSelectedIds((prev) => {
      const allSelected = items.length > 0 && items.every((item) => prev.has(item.media_asset_id));
      return allSelected ? new Set() : new Set(items.map((item) => item.media_asset_id));
    });
  };

  const openConfirm = (kind: "deleteAssets" | "retryDeleting") => {
    setDryRunResult(null);
    setConfirmAction({ kind, items: selectedItems });
  };

  const handleDryRun = async () => {
    if (!confirmAction || confirmAction.kind === "deleteOrphans" || confirmAction.kind === "runScan") return;
    const mutation = confirmAction.kind === "deleteAssets" ? deleteAssets : retryDeleting;
    const result = await mutation.mutateAsync({
      dry_run: true,
      media_asset_ids: confirmAction.items.map((item) => item.media_asset_id),
    });
    if (result) setDryRunResult(result);
  };

  const handleConfirm = async (reason: string) => {
    if (!confirmAction || confirmAction.kind === "deleteOrphans" || confirmAction.kind === "runScan") return;
    const mutation = confirmAction.kind === "deleteAssets" ? deleteAssets : retryDeleting;
    const result = await mutation.mutateAsync({
      dry_run: false,
      reason,
      media_asset_ids: confirmAction.items.map((item) => item.media_asset_id),
    });
    if (result) setLastResult(result);
    setConfirmAction(null);
    setDryRunResult(null);
    setSelectedIds(new Set());
  };

  return (
    <AdminMediaPageTemplate activeTab="active">
      <PageTemplateSection>
        <PageSection
          header={{
            title: t("admin.media.tabs.active"),
            actions: (
              <div className="flex gap-2">
                <Button
                  variant="outline"
                  size="sm"
                  disabled={selectedItems.length === 0}
                  onClick={() => openConfirm("deleteAssets")}
                >
                  {t("admin.media.assets.actions.delete")}
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  disabled={selectedItems.length === 0}
                  onClick={() => openConfirm("retryDeleting")}
                >
                  {t("admin.media.assets.actions.retryDeleting")}
                </Button>
              </div>
            ),
          }}
          contentClassName="space-y-4"
        >
          <div className="flex items-center gap-2">
            <EnumFilterSelect
              label={t("admin.media.assets.cleanupStatusFilterLabel")}
              ariaLabel={t("admin.media.assets.cleanupStatusFilterLabel")}
              value={cleanupStatusFilter}
              onValueChange={(value) => {
                setCleanupStatusFilter(value);
                setCursor(null);
                setSelectedIds(new Set());
              }}
              options={cleanupStatusFilterOptions}
            />
          </div>
          <AdminMediaAssetTable
            items={items}
            isLoading={isLoading}
            error={error}
            formatDisplay={formatDisplay}
            selectedIds={selectedIds}
            onToggleSelected={toggleSelected}
            onToggleSelectAll={toggleSelectAll}
          />
          {data?.next_cursor && (
            <div className="flex justify-center">
              <Button
                variant="outline"
                onClick={() => {
                  setSelectedIds(new Set());
                  setCursor(data.next_cursor);
                }}
              >
                {t("admin.media.loadMore")}
              </Button>
            </div>
          )}
        </PageSection>
      </PageTemplateSection>

      {lastResult && <AdminMediaOperationResultSection result={lastResult} />}

      <AdminMediaConfirmDialog
        action={confirmAction}
        onOpenChange={(open) => {
          if (!open) {
            setConfirmAction(null);
            setDryRunResult(null);
          }
        }}
        onDryRun={handleDryRun}
        onConfirm={handleConfirm}
        dryRunResult={dryRunResult}
        isDryRunPending={Boolean(activeMutation?.isPending)}
        isConfirmPending={Boolean(activeMutation?.isPending)}
      />
    </AdminMediaPageTemplate>
  );
};
