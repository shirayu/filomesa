import { useTranslation } from "react-i18next";
import { PageState } from "@/components/layout/body";
import type { VersionInfoResponse } from "@/types/api/types.gen";
import { DatabaseVersionDetails } from "./DatabaseVersionDetails";

interface VersionInfoDetailsProps {
  error: string | null;
  isLoading: boolean;
  versionInfo: VersionInfoResponse | null;
}

export const VersionInfoDetails = ({ error, isLoading, versionInfo }: VersionInfoDetailsProps) => {
  const { t } = useTranslation();

  if (error) {
    return <PageState variant="error">{error}</PageState>;
  }

  if (isLoading) {
    return <PageState variant="loading">{t("common.states.loading")}</PageState>;
  }

  if (!versionInfo) {
    return <PageState variant="empty">{t("admin.dashboard.versionInfo.unavailable")}</PageState>;
  }

  const rows = [
    [t("admin.dashboard.versionInfo.applicationVersion"), versionInfo.build.application_version],
    [
      t("admin.dashboard.versionInfo.sourceRevision"),
      versionInfo.build.source_revision || t("admin.dashboard.versionInfo.notAvailable"),
    ],
    [t("admin.dashboard.versionInfo.runtimeContract"), versionInfo.internal.runtime_contract_version],
    [t("admin.dashboard.versionInfo.workflowSchema"), versionInfo.internal.workflow_schema_version],
    [t("admin.dashboard.versionInfo.chatExportFormats"), versionInfo.portable.chat_export_format_versions.join(", ")],
    [
      t("admin.dashboard.versionInfo.userSettingsExportSchema"),
      versionInfo.portable.user_settings_export_schema_version,
    ],
    [
      t("admin.dashboard.versionInfo.llamaSwapMinimumSupportedVersion"),
      versionInfo.external.llama_swap_minimum_supported_version,
    ],
  ];

  return (
    <div>
      <dl className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        {rows.map(([label, value], index) => (
          <div key={label} className="min-w-0">
            <dt className="text-sm text-muted-foreground">{label}</dt>
            <dd className={`mt-1 break-all font-medium ${index === 1 ? "font-mono select-all" : ""}`}>{value}</dd>
          </div>
        ))}
      </dl>
      <div className="border-t border-border mt-4 pt-4">
        <h3 className="mb-2 text-sm font-medium">{t("admin.dashboard.versionInfo.databaseTitle")}</h3>
        <DatabaseVersionDetails database={versionInfo.database} />
      </div>
    </div>
  );
};
