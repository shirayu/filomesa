import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { getAdminDashboardBackLink, TabbedPageTemplate } from "@/components/layout/page-templates";
import { Button } from "@/components/ui/button";
import { ROUTES } from "@/constants/routes.gen";
import { VISUAL_CATEGORIES } from "@/constants/visual-categories";

type AdminMediaTab = "active" | "orphans" | "scan";

interface AdminMediaPageTemplateProps {
  activeTab: AdminMediaTab;
  children: ReactNode;
}

export const AdminMediaPageTemplate = ({ activeTab, children }: AdminMediaPageTemplateProps) => {
  const { t } = useTranslation();
  const MediaIcon = VISUAL_CATEGORIES.media.icon;
  const mediaTone = VISUAL_CATEGORIES.media.tone;

  return (
    <TabbedPageTemplate
      backLink={getAdminDashboardBackLink(t("admin.dashboard.back"))}
      header={{
        title: t("admin.media.title"),
        icon: MediaIcon,
        iconClassName: mediaTone.icon,
        iconSurfaceClassName: mediaTone.surface,
      }}
      actions={
        <Button asChild variant="outline" size="sm">
          <Link to={ROUTES.ADMIN_MEDIA_SETTINGS}>{t("admin.media.tabs.settings")}</Link>
        </Button>
      }
      tabsLabel={t("admin.media.tabs.label")}
      tabs={[
        { to: ROUTES.ADMIN_MEDIA_ORPHANS, label: t("admin.media.tabs.orphans"), active: activeTab === "orphans" },
        { to: ROUTES.ADMIN_MEDIA_SCAN_ROOT, label: t("admin.media.tabs.scan"), active: activeTab === "scan" },
        { to: ROUTES.ADMIN_MEDIA_ACTIVE, label: t("admin.media.tabs.active"), active: activeTab === "active" },
      ]}
    >
      {children}
    </TabbedPageTemplate>
  );
};
