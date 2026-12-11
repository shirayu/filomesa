import { AlertCircle, CheckCircle2 } from "lucide-react";
import { type ChangeEvent, useRef } from "react";
import { useTranslation } from "react-i18next";
import { InlineNotice, PageSection } from "@/components/layout/body";
import { DashboardPageTemplate, getSettingsBackLink, PageTemplateSection } from "@/components/layout/page-templates";
import { Button } from "@/components/ui/button";
import { getRouteDisplayCategory, getRouteDisplayIcon } from "@/constants/route-meta";
import { ROUTES } from "@/constants/routes.gen";
import { VISUAL_CATEGORIES } from "@/constants/visual-categories";
import { settingImportRegionLabel } from "@/features/settings/user/importExport/regionLabels";
import { SETTING_IMPORT_REGIONS } from "@/features/settings/user/importExport/regionMapping";
import { useSettingImport } from "@/features/settings/user/importExport/useSettingImport";
import { useApiErrorHandler } from "@/hooks/api/useApiErrorHandler";
import { usePageTitle } from "@/hooks/usePageTitle";
import { cn } from "@/lib/utils";

const regionResultLabel = (succeeded: boolean, t: (key: string) => string): string =>
  succeeded
    ? t("userSettings.exportImport.import.results.regionSucceeded")
    : t("userSettings.exportImport.import.results.regionFailed");

export function SettingsImportPage() {
  const { t } = useTranslation();
  const { normalizeError } = useApiErrorHandler("settings");
  usePageTitle(t("userSettings.exportImport.import.title"));
  const route = ROUTES.SETTINGS_IMPORT_ROOT;
  const Icon = getRouteDisplayIcon(route);
  const category = getRouteDisplayCategory(route);
  const tone = VISUAL_CATEGORIES[category].tone;
  const { isImporting, outcome, importFromFileContent } = useSettingImport();
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const handleFileChange = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    const reader = new FileReader();
    reader.onload = (e) => {
      const content = e.target?.result;
      if (typeof content === "string") void importFromFileContent(content);
    };
    reader.readAsText(file);
  };

  const header = {
    title: t("userSettings.exportImport.import.title"),
    icon: Icon,
    iconClassName: tone.icon,
    iconSurfaceClassName: tone.surface,
  };

  return (
    <DashboardPageTemplate backLink={getSettingsBackLink(t("userSettings.dashboard.back"))} header={header}>
      <PageTemplateSection>
        <PageSection
          header={{ title: t("userSettings.exportImport.import.title"), category }}
          contentClassName="space-y-4"
        >
          <Button
            type="button"
            onClick={() => fileInputRef.current?.click()}
            disabled={isImporting}
            data-testid="setting-import-trigger"
          >
            {isImporting ? t("common.states.saving") : t("userSettings.exportImport.import.action")}
          </Button>
          <input
            ref={fileInputRef}
            type="file"
            accept=".json,application/json"
            className="hidden"
            onChange={handleFileChange}
            data-testid="setting-import-file-input"
          />

          {outcome?.kind === "validationError" ? (
            <InlineNotice variant="error" title={t("userSettings.exportImport.import.messages.failure")}>
              {outcome.message}
            </InlineNotice>
          ) : null}

          {outcome?.kind === "applied" ? (
            <div className="space-y-2" data-testid="setting-import-result">
              {outcome.summary.failedRegions.length > 0 ? (
                <InlineNotice variant="error" title={t("userSettings.exportImport.import.messages.partialFailure")}>
                  {t("userSettings.exportImport.import.results.failed", {
                    regions: outcome.summary.failedRegions
                      .map((region) => settingImportRegionLabel(region, t))
                      .join(", "),
                  })}
                </InlineNotice>
              ) : null}

              <ul className="w-fit min-w-80 divide-y divide-border rounded-md border border-border">
                {SETTING_IMPORT_REGIONS.map((region) => {
                  const result = outcome.summary.results.find((entry) => entry.region === region);
                  const succeeded = result?.status === "success";
                  const Icon = succeeded ? CheckCircle2 : AlertCircle;
                  return (
                    <li key={region} className="px-3 py-1.5 text-sm">
                      <div className="flex items-center gap-2">
                        <Icon
                          className={cn("h-4 w-4 shrink-0", succeeded ? "text-success-foreground" : "text-destructive")}
                          aria-hidden="true"
                        />
                        <span className="flex-1">{settingImportRegionLabel(region, t)}</span>
                        <span className={cn("font-medium", succeeded ? "text-success-foreground" : "text-destructive")}>
                          {regionResultLabel(succeeded, t)}
                        </span>
                      </div>
                      {result?.status === "failure" ? (
                        <p className="mt-0.5 pl-6 text-xs text-destructive">
                          {
                            normalizeError(result.error, t("userSettings.exportImport.import.results.regionFailed"), t)
                              .message
                          }
                        </p>
                      ) : null}
                    </li>
                  );
                })}
              </ul>
            </div>
          ) : null}
        </PageSection>
      </PageTemplateSection>
    </DashboardPageTemplate>
  );
}
