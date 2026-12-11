import { HardDriveDownload, Settings } from "lucide-react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { AdminSettingsPageTemplate } from "@/components/layout/admin-settings-page-template";
import { Button } from "@/components/ui/button";
import { getRouteDisplayCategory } from "@/constants/route-meta";
import { ROUTES } from "@/constants/routes.gen";
import { VISUAL_CATEGORIES } from "@/constants/visual-categories";
import { AdminExportSettingsForm } from "@/features/settings/admin/components/AdminExportSettingsForm";
import { usePageTitle } from "@/hooks/usePageTitle";

export function AdminExportSettingsPage() {
  const { t } = useTranslation();
  const title = t("settings.sections.exportLimits");
  usePageTitle(title);
  const category = getRouteDisplayCategory(ROUTES.ADMIN_MEDIA_EXPORT_SETTINGS);
  const tone = VISUAL_CATEGORIES[category].tone;

  return (
    <AdminSettingsPageTemplate
      header={{
        title,
        icon: HardDriveDownload,
        iconClassName: tone.icon,
        iconSurfaceClassName: tone.surface,
      }}
      headerActions={
        <Button asChild variant="outline" size="sm">
          <Link to={ROUTES.ADMIN_MEDIA_SETTINGS}>
            <Settings className={`h-4 w-4 ${tone.icon}`} />
            {t("admin.media.links.settings")}
          </Link>
        </Button>
      }
    >
      {({ settings, onEditSuccess, setPageFormActions }) => (
        <AdminExportSettingsForm
          settings={settings}
          onEditSuccess={onEditSuccess}
          setPageFormActions={setPageFormActions}
          category={category}
        />
      )}
    </AdminSettingsPageTemplate>
  );
}
