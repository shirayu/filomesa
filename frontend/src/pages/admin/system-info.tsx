import { RefreshCw } from "lucide-react";
import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { PageSection, PageState } from "@/components/layout/body";
import { getAdminDashboardBackLink, ListPageTemplate, PageTemplateSection } from "@/components/layout/page-templates";
import { Button } from "@/components/ui/button";
import { getRouteDisplayCategory, getRouteDisplayIcon, getRouteDisplayTone } from "@/constants/route-meta";
import { ROUTES } from "@/constants/routes.gen";
import { ReleaseUpdateDetails } from "@/features/admin-system/ReleaseUpdateDetails";
import { SystemStatusGrid } from "@/features/admin-system/SystemStatusGrid";
import { useSystemStatus } from "@/features/admin-system/useSystemStatus";
import { useVersionInfo } from "@/features/admin-system/useVersionInfo";
import { VersionInfoDetails } from "@/features/admin-system/VersionInfoDetails";
import { usePageTitle } from "@/hooks/usePageTitle";
import { useDateTime } from "@/lib/datetime";

interface RefreshActionProps {
  isLoading: boolean;
  onRefresh: () => void;
}

const RefreshAction = ({ isLoading, onRefresh }: RefreshActionProps) => {
  const { t } = useTranslation();
  return (
    <Button variant="ghost" size="sm" onClick={onRefresh} disabled={isLoading}>
      <RefreshCw className={`h-4 w-4 mr-2 ${isLoading ? "animate-spin" : ""}`} />
      {t("common.actions.refresh")}
    </Button>
  );
};

export const AdminSystemInfoPage = () => {
  const { t } = useTranslation();
  const title = t("admin.dashboard.systemInfo.title");
  usePageTitle(title);
  const { formatDisplay } = useDateTime();
  const status = useSystemStatus();
  const version = useVersionInfo();
  const RouteIcon = getRouteDisplayIcon(ROUTES.ADMIN_SYSTEM_INFO);
  const category = getRouteDisplayCategory(ROUTES.ADMIN_SYSTEM_INFO);
  const tone = getRouteDisplayTone(ROUTES.ADMIN_SYSTEM_INFO);

  const statusDescription = status.systemStatus?.timestamp
    ? t("admin.dashboard.lastUpdated", { timestamp: formatDisplay(status.systemStatus.timestamp) })
    : t("admin.dashboard.systemInfo.operationalDescription");

  let statusContent: ReactNode = null;
  if (status.error) {
    statusContent = <PageState variant="error">{status.error}</PageState>;
  } else if (status.isLoading) {
    statusContent = <PageState variant="loading">{t("common.states.loading")}</PageState>;
  } else if (status.systemStatus) {
    statusContent = <SystemStatusGrid systemStatus={status.systemStatus} />;
  }

  return (
    <ListPageTemplate
      backLink={getAdminDashboardBackLink(t("admin.dashboard.back"))}
      header={{
        title,
        icon: RouteIcon,
        iconClassName: tone.icon,
        iconSurfaceClassName: tone.surface,
      }}
    >
      <PageTemplateSection>
        <PageSection
          header={{
            title: t("admin.dashboard.systemInfo.operationalTitle"),
            description: statusDescription,
            category,
            actions: <RefreshAction isLoading={status.isLoading} onRefresh={status.refresh} />,
          }}
        >
          {statusContent}
        </PageSection>
      </PageTemplateSection>
      <PageTemplateSection>
        <PageSection
          header={{
            title: t("admin.dashboard.systemInfo.versionTitle"),
            description: t("admin.dashboard.versionInfo.description"),
            category,
            actions: <RefreshAction isLoading={version.isLoading} onRefresh={version.refresh} />,
          }}
        >
          <VersionInfoDetails error={version.error} isLoading={version.isLoading} versionInfo={version.versionInfo} />
        </PageSection>
      </PageTemplateSection>
      <PageTemplateSection>
        <PageSection
          header={{
            title: t("admin.dashboard.systemInfo.releaseTitle"),
            description: t("admin.dashboard.systemInfo.releaseDescription"),
            category,
          }}
        >
          <ReleaseUpdateDetails error={version.error} isLoading={version.isLoading} versionInfo={version.versionInfo} />
        </PageSection>
      </PageTemplateSection>
    </ListPageTemplate>
  );
};
