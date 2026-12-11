import { useState } from "react";
import { useTranslation } from "react-i18next";
import { PageSection } from "@/components/layout/body";
import { DashboardPageTemplate, getSettingsBackLink, PageTemplateSection } from "@/components/layout/page-templates";
import { Button } from "@/components/ui/button";
import { getRouteDisplayCategory, getRouteDisplayIcon } from "@/constants/route-meta";
import { ROUTES } from "@/constants/routes.gen";
import { VISUAL_CATEGORIES } from "@/constants/visual-categories";
import { downloadSettingExport } from "@/features/settings/user/importExport/exportSettingFile";
import { useApiErrorHandler } from "@/hooks/api/useApiErrorHandler";
import { useNotificationActions } from "@/hooks/useNotifications";
import { usePageTitle } from "@/hooks/usePageTitle";
import { apiClient } from "@/lib/api-client";
import { exportUserSettingsApiUsersMeSettingsExportGet } from "@/types/api";

export function SettingsExportPage() {
  const { t } = useTranslation();
  const { handleError } = useApiErrorHandler("settings");
  usePageTitle(t("userSettings.exportImport.export.title"));
  const route = ROUTES.SETTINGS_EXPORT_ROOT;
  const Icon = getRouteDisplayIcon(route);
  const category = getRouteDisplayCategory(route);
  const tone = VISUAL_CATEGORIES[category].tone;
  const { notify } = useNotificationActions();
  const [isExporting, setIsExporting] = useState(false);

  const handleExport = async () => {
    setIsExporting(true);
    try {
      const response = await exportUserSettingsApiUsersMeSettingsExportGet({ client: apiClient });
      if (!response.data) {
        throw new Error("Setting export response has no data");
      }
      downloadSettingExport(response.data);
      notify({
        kind: "user-message",
        level: "success",
        source: "settings",
        message: t("userSettings.exportImport.export.messages.success"),
      });
    } catch (error) {
      const operationMessage = t("userSettings.exportImport.export.messages.failure");
      handleError(error, operationMessage);
    } finally {
      setIsExporting(false);
    }
  };

  const header = {
    title: t("userSettings.exportImport.export.title"),
    icon: Icon,
    iconClassName: tone.icon,
    iconSurfaceClassName: tone.surface,
  };

  return (
    <DashboardPageTemplate backLink={getSettingsBackLink(t("userSettings.dashboard.back"))} header={header}>
      <PageTemplateSection>
        <PageSection header={{ title: t("userSettings.exportImport.export.title"), category }}>
          <Button
            type="button"
            onClick={() => void handleExport()}
            disabled={isExporting}
            data-testid="setting-export-trigger"
          >
            {isExporting ? t("common.states.saving") : t("userSettings.exportImport.export.action")}
          </Button>
        </PageSection>
      </PageTemplateSection>
    </DashboardPageTemplate>
  );
}
