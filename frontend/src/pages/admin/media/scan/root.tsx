import { useState } from "react";
import { useTranslation } from "react-i18next";
import { PageSection } from "@/components/layout/body";
import { PageTemplateSection } from "@/components/layout/page-templates";
import { Button } from "@/components/ui/button";
import { AdminMediaConfirmDialog } from "@/features/admin-media/components/AdminMediaConfirmDialog";
import { AdminMediaPageTemplate } from "@/features/admin-media/components/AdminMediaPageTemplate";
import { AdminMediaScanRunTable } from "@/features/admin-media/components/AdminMediaScanRunTable";
import { useAdminMediaScanRuns, useCreateAdminMediaScanRun } from "@/features/admin-media/hooks/useAdminMediaScanRuns";
import type { AdminMediaConfirmAction } from "@/features/admin-media/types/adminMediaActions";
import { usePageTitle } from "@/hooks/usePageTitle";
import { useDateTime } from "@/lib/datetime";

export const AdminMediaScanRunsPage = () => {
  const { t } = useTranslation();
  usePageTitle(t("admin.media.title"));
  const { formatDisplay } = useDateTime();
  const [cursor, setCursor] = useState<string | null>(null);
  const [confirmAction, setConfirmAction] = useState<AdminMediaConfirmAction | null>(null);

  const { data, isLoading, error } = useAdminMediaScanRuns({ cursor });
  const createScanRun = useCreateAdminMediaScanRun();

  const handleConfirm = async (reason: string) => {
    await createScanRun.mutateAsync({ reason });
    setConfirmAction(null);
  };

  return (
    <AdminMediaPageTemplate activeTab="scan">
      <PageTemplateSection>
        <PageSection
          header={{
            title: t("admin.media.tabs.scan"),
            actions: (
              <Button variant="outline" size="sm" onClick={() => setConfirmAction({ kind: "runScan" })}>
                {t("admin.media.scan.actions.run")}
              </Button>
            ),
          }}
          contentClassName="space-y-4"
        >
          <AdminMediaScanRunTable
            items={data?.items ?? []}
            isLoading={isLoading}
            error={error}
            formatDisplay={formatDisplay}
          />
          {data?.next_cursor && (
            <div className="flex justify-center">
              <Button variant="outline" onClick={() => setCursor(data.next_cursor ?? null)}>
                {t("admin.media.loadMore")}
              </Button>
            </div>
          )}
        </PageSection>
      </PageTemplateSection>

      <AdminMediaConfirmDialog
        action={confirmAction}
        onOpenChange={(open) => {
          if (!open) setConfirmAction(null);
        }}
        onDryRun={() => {}}
        onConfirm={handleConfirm}
        dryRunResult={null}
        isDryRunPending={false}
        isConfirmPending={createScanRun.isPending}
      />
    </AdminMediaPageTemplate>
  );
};
