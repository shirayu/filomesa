import { useTranslation } from "react-i18next";
import { AdminSettingsPageTemplate } from "@/components/layout/admin-settings-page-template";
import { getRouteDisplayCategory, getRouteDisplayIcon } from "@/constants/route-meta";
import { ROUTES } from "@/constants/routes.gen";
import { VISUAL_CATEGORIES } from "@/constants/visual-categories";
import { AdminMaintenanceSettingsForm } from "@/features/settings/admin/components/AdminMaintenanceSettingsForm";
import { usePageTitle } from "@/hooks/usePageTitle";

export function AdminMaintenanceSettingsPage() {
  const { t } = useTranslation();
  const title = t("admin.dashboard.shortcuts.items.maintenanceSettings");
  usePageTitle(title);
  const category = getRouteDisplayCategory(ROUTES.ADMIN_MAINTENANCE_SETTINGS);
  const tone = VISUAL_CATEGORIES[category].tone;
  const RouteIcon = getRouteDisplayIcon(ROUTES.ADMIN_MAINTENANCE_SETTINGS);

  return (
    <AdminSettingsPageTemplate
      header={{
        title,
        icon: RouteIcon,
        iconClassName: tone.icon,
        iconSurfaceClassName: tone.surface,
      }}
    >
      {({ settings, onEditSuccess, setPageFormActions }) => (
        <AdminMaintenanceSettingsForm
          settings={settings}
          onEditSuccess={onEditSuccess}
          setPageFormActions={setPageFormActions}
          category={category}
        />
      )}
    </AdminSettingsPageTemplate>
  );
}
