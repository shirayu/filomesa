import { useState } from "react";
import { useTranslation } from "react-i18next";
import { PageSection } from "@/components/layout/body";
import { PageTemplateSection } from "@/components/layout/page-templates";
import { Button } from "@/components/ui/button";
import { AdminMediaConfirmDialog } from "@/features/admin-media/components/AdminMediaConfirmDialog";
import { AdminMediaOperationResultSection } from "@/features/admin-media/components/AdminMediaOperationResultSection";
import { AdminMediaOrphanTable } from "@/features/admin-media/components/AdminMediaOrphanTable";
import { AdminMediaPageTemplate } from "@/features/admin-media/components/AdminMediaPageTemplate";
import { useAdminMediaOrphans, useDeleteAdminMediaOrphans } from "@/features/admin-media/hooks/useAdminMediaOrphans";
import type { AdminMediaConfirmAction } from "@/features/admin-media/types/adminMediaActions";
import { usePageTitle } from "@/hooks/usePageTitle";
import { useDateTime } from "@/lib/datetime";
import type { AdminMediaOperationResponse, AdminMediaOrphanItem } from "@/types/api/types.gen";
import type { OrphanCandidateId } from "@/types/semantic-types.gen";

export const AdminMediaOrphansPage = () => {
  const { t } = useTranslation();
  usePageTitle(t("admin.media.title"));
  const { formatDisplay } = useDateTime();
  const [cursor, setCursor] = useState<string | null>(null);
  const [selectedIds, setSelectedIds] = useState<Set<OrphanCandidateId>>(new Set());
  const [confirmAction, setConfirmAction] = useState<AdminMediaConfirmAction | null>(null);
  const [dryRunResult, setDryRunResult] = useState<AdminMediaOperationResponse | null>(null);
  const [lastResult, setLastResult] = useState<AdminMediaOperationResponse | null>(null);

  const { data, isLoading, error } = useAdminMediaOrphans({ cursor });
  const deleteOrphans = useDeleteAdminMediaOrphans();

  const items = data?.items ?? [];
  const selectedItems = items.filter((item) => selectedIds.has(item.orphan_candidate_id));

  const toggleSelected = (item: AdminMediaOrphanItem) => {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(item.orphan_candidate_id)) {
        next.delete(item.orphan_candidate_id);
      } else {
        next.add(item.orphan_candidate_id);
      }
      return next;
    });
  };

  const toggleSelectAll = () => {
    setSelectedIds((prev) => {
      const allSelected = items.length > 0 && items.every((item) => prev.has(item.orphan_candidate_id));
      return allSelected ? new Set() : new Set(items.map((item) => item.orphan_candidate_id));
    });
  };

  const openConfirm = () => {
    setDryRunResult(null);
    setConfirmAction({ kind: "deleteOrphans", items: selectedItems });
  };

  const handleDryRun = async () => {
    if (confirmAction?.kind !== "deleteOrphans") return;
    const result = await deleteOrphans.mutateAsync({
      dry_run: true,
      orphan_candidate_ids: confirmAction.items.map((item) => item.orphan_candidate_id),
      cursor: cursor ?? undefined,
    });
    if (result) setDryRunResult(result);
  };

  const handleConfirm = async (reason: string) => {
    if (confirmAction?.kind !== "deleteOrphans") return;
    const result = await deleteOrphans.mutateAsync({
      dry_run: false,
      reason,
      orphan_candidate_ids: confirmAction.items.map((item) => item.orphan_candidate_id),
      cursor: cursor ?? undefined,
    });
    if (result) setLastResult(result);
    setConfirmAction(null);
    setDryRunResult(null);
    setSelectedIds(new Set());
  };

  return (
    <AdminMediaPageTemplate activeTab="orphans">
      <PageTemplateSection>
        <PageSection
          header={{
            title: t("admin.media.tabs.orphans"),
            actions: (
              <Button variant="outline" size="sm" disabled={selectedItems.length === 0} onClick={openConfirm}>
                {t("admin.media.orphans.actions.delete")}
              </Button>
            ),
          }}
          contentClassName="space-y-4"
        >
          <AdminMediaOrphanTable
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
        isDryRunPending={deleteOrphans.isPending}
        isConfirmPending={deleteOrphans.isPending}
      />
    </AdminMediaPageTemplate>
  );
};
