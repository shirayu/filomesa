import { useTranslation } from "react-i18next";
import { DashboardShortcutCard, DashboardShortcutGroupList } from "@/components/layout/body";
import { DashboardPageTemplate, PageTemplateSection } from "@/components/layout/page-templates";
import { ADMIN_SHORTCUT_GROUPS, getRouteDisplayIcon, ROUTE_DISPLAY_META } from "@/constants/route-meta";
import { ROUTES } from "@/constants/routes.gen";
import { VISUAL_CATEGORIES } from "@/constants/visual-categories";
import { usePageTitle } from "@/hooks/usePageTitle";

export const AdminDashboardPage = () => {
  const { t } = useTranslation();
  usePageTitle(t("admin.dashboard.title"));
  const DashboardIcon = getRouteDisplayIcon(ROUTES.ADMIN_ROOT);
  const dashboardCategory = ROUTE_DISPLAY_META[ROUTES.ADMIN_ROOT].category;
  const dashboardTone = VISUAL_CATEGORIES[dashboardCategory].tone;

  return (
    <DashboardPageTemplate
      header={{
        title: t("admin.dashboard.title"),
        icon: DashboardIcon,
        iconClassName: dashboardTone.icon,
        iconSurfaceClassName: dashboardTone.surface,
      }}
    >
      <PageTemplateSection>
        <DashboardShortcutGroupList
          groups={ADMIN_SHORTCUT_GROUPS.map((group) => ({
            groupId: group.groupId,
            title: t(group.titleKey),
            children: group.items.map((route) => {
              const meta = ROUTE_DISPLAY_META[route];
              return <DashboardShortcutCard key={route} to={route} title={t(meta.labelKey)} variant="compact" />;
            }),
          }))}
        />
      </PageTemplateSection>
    </DashboardPageTemplate>
  );
};
