import { useTranslation } from "react-i18next";
import { AdminSettingsPageTemplate } from "@/components/layout/admin-settings-page-template";
import { SettingsReadOnlyGroup, SettingsReadOnlyRow } from "@/components/layout/body";
import { getRouteDisplayCategory, getRouteDisplayIcon, ROUTE_DISPLAY_META } from "@/constants/route-meta";
import { ROUTES } from "@/constants/routes.gen";
import { VISUAL_CATEGORIES } from "@/constants/visual-categories";
import { DatabaseSettingsSection } from "@/features/settings/admin/components/DatabaseSettingsSection";
import { MaintenanceSettingsSection } from "@/features/settings/admin/components/MaintenanceSettingsSection";
import { ACCESS_SESSION_EXPIRE_SECONDS_DEFAULT } from "@/features/settings/admin/utils/settingDefaults";
import { usePageTitle } from "@/hooks/usePageTitle";

export function AdminInfoPage() {
  const { t } = useTranslation();
  const title = t(ROUTE_DISPLAY_META[ROUTES.ADMIN_INFO].labelKey);
  usePageTitle(title);
  const category = getRouteDisplayCategory(ROUTES.ADMIN_INFO);
  const tone = VISUAL_CATEGORIES[category].tone;
  const RouteIcon = getRouteDisplayIcon(ROUTES.ADMIN_INFO);

  return (
    <AdminSettingsPageTemplate
      header={{
        title,
        icon: RouteIcon,
        iconClassName: tone.icon,
        iconSurfaceClassName: tone.surface,
      }}
    >
      {({ settings }) => {
        const accessSessionExpireSeconds = settings.auth.access_session_expire_seconds;
        return (
          <>
            <SettingsReadOnlyGroup title={t("settings.sections.cors")} category={category}>
              <SettingsReadOnlyRow label={t("settings.fields.origins")} value={settings.cors.origins} />
              <SettingsReadOnlyRow label={t("settings.fields.credentials")} value={settings.cors.credentials} />
              <SettingsReadOnlyRow label={t("settings.fields.methods")} value={settings.cors.methods} />
              <SettingsReadOnlyRow label={t("settings.fields.headers")} value={settings.cors.headers} />
            </SettingsReadOnlyGroup>

            <DatabaseSettingsSection settings={settings} category={category} t={t} />

            <SettingsReadOnlyGroup title={t("settings.sections.auth")} category={category}>
              <SettingsReadOnlyRow
                label={t("settings.fields.accessSessionExpireSeconds")}
                value={accessSessionExpireSeconds}
                hint={
                  accessSessionExpireSeconds === ACCESS_SESSION_EXPIRE_SECONDS_DEFAULT
                    ? null
                    : t("settings.defaults.differsFromDefault", { value: ACCESS_SESSION_EXPIRE_SECONDS_DEFAULT })
                }
              />
              <SettingsReadOnlyRow
                label={t("settings.fields.refreshTokenExpireSeconds")}
                value={settings.auth.refresh_token_expire_seconds}
              />
              <SettingsReadOnlyRow label={t("settings.fields.cookieSecure")} value={settings.auth.cookie_secure} />
              <SettingsReadOnlyRow label={t("settings.fields.cookieSameSite")} value={settings.auth.cookie_same_site} />
              <SettingsReadOnlyRow
                label={t("settings.fields.cookieDomain")}
                value={settings.auth.cookie_domain ?? "-"}
              />
            </SettingsReadOnlyGroup>

            <SettingsReadOnlyGroup title={t("settings.sections.security")} category={category}>
              <SettingsReadOnlyRow
                label={t("settings.fields.xContentTypeOptions")}
                value={settings.security.x_content_type_options}
              />
              <SettingsReadOnlyRow
                label={t("settings.fields.referrerPolicy")}
                value={settings.security.referrer_policy}
              />
              <SettingsReadOnlyRow
                label={t("settings.fields.contentSecurityPolicy")}
                value={settings.security.content_security_policy}
              />
            </SettingsReadOnlyGroup>

            <MaintenanceSettingsSection settings={settings} category={category} t={t} />
          </>
        );
      }}
    </AdminSettingsPageTemplate>
  );
}
