import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { AdminSettingsPageTemplate } from "@/components/layout/admin-settings-page-template";
import { RouteDisplayIcon } from "@/components/RouteDisplayIcon";
import { Button } from "@/components/ui/button";
import { getRouteDisplayCategory, getRouteDisplayIcon } from "@/constants/route-meta";
import { ROUTES } from "@/constants/routes.gen";
import { VISUAL_CATEGORIES } from "@/constants/visual-categories";
import { AdminMediaSettingsForm } from "@/features/settings/admin/components/AdminMediaSettingsForm";
import { usePageTitle } from "@/hooks/usePageTitle";

export function AdminMediaSettingsPage() {
  const { t } = useTranslation();
  const title = t("settings.sections.media");
  usePageTitle(title);
  const category = getRouteDisplayCategory(ROUTES.ADMIN_MEDIA_SETTINGS);
  const tone = VISUAL_CATEGORIES[category].tone;
  const RouteIcon = getRouteDisplayIcon(ROUTES.ADMIN_MEDIA_SETTINGS);

  return (
    <AdminSettingsPageTemplate
      header={{
        title,
        icon: RouteIcon,
        iconClassName: tone.icon,
        iconSurfaceClassName: tone.surface,
      }}
      headerActions={
        <div className="flex gap-2">
          <Button asChild variant="outline" size="sm">
            <Link to={ROUTES.ADMIN_MEDIA_EXPORT_SETTINGS}>{t("admin.media.links.exportSettings")}</Link>
          </Button>
          <Button asChild variant="outline" size="sm">
            <Link to={ROUTES.ADMIN_MEDIA_ROOT}>
              <RouteDisplayIcon route={ROUTES.ADMIN_MEDIA_ROOT} className={`h-4 w-4 ${tone.icon}`} />
              {t("admin.media.links.maintenance")}
            </Link>
          </Button>
        </div>
      }
    >
      {({ settings, onEditSuccess, setPageFormActions }) => (
        <AdminMediaSettingsForm
          settings={settings}
          onEditSuccess={onEditSuccess}
          setPageFormActions={setPageFormActions}
          category={category}
        />
      )}
    </AdminSettingsPageTemplate>
  );
}
