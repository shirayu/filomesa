import type { TFunction } from "i18next";
import { useTranslation } from "react-i18next";
import { DashboardShortcutCard, DashboardShortcutGroupList } from "@/components/layout/body";
import { DashboardPageTemplate, PageTemplateSection } from "@/components/layout/page-templates";
import {
  getRouteDisplayIcon,
  getRouteDisplayTone,
  ROUTE_DISPLAY_META,
  type RouteWithDisplayMeta,
} from "@/constants/route-meta";
import { ROUTES } from "@/constants/routes.gen";
import { usePageTitle } from "@/hooks/usePageTitle";

const SETTINGS_SHORTCUT_GROUPS = [
  {
    groupId: "experience",
    titleKey: "userSettings.dashboard.shortcuts.experience.title",
    items: [
      ROUTES.SETTINGS_DISPLAY_ROOT,
      ROUTES.SETTINGS_CHAT_ROOT,
      ROUTES.SETTINGS_TITLE_GENERATION_ROOT,
      ROUTES.SETTINGS_MEDIA_ROOT,
    ],
  },
  {
    groupId: "account",
    titleKey: "userSettings.dashboard.shortcuts.account.title",
    items: [ROUTES.SETTINGS_PROFILE_ROOT, ROUTES.SETTINGS_PASSWORD_ROOT, ROUTES.SETTINGS_SESSIONS_ROOT],
  },
  {
    groupId: "runtime",
    titleKey: "userSettings.dashboard.shortcuts.runtime.title",
    items: [ROUTES.SETTINGS_NOTIFICATIONS_ROOT],
  },
  {
    groupId: "data",
    titleKey: "userSettings.dashboard.shortcuts.data.title",
    items: [ROUTES.SETTINGS_EXPORT_ROOT, ROUTES.SETTINGS_IMPORT_ROOT],
  },
] as const;

const SETTINGS_RELATED_SHORTCUT_GROUPS = [
  {
    groupId: "relatedPages",
    titleKey: "userSettings.dashboard.shortcuts.relatedPages.title",
    items: [ROUTES.MODELS_ROOT, ROUTES.MEDIA, ROUTES.EXPORTS, ROUTES.LICENSES],
  },
] as const;

const buildShortcutGroups = (
  t: TFunction,
  groups: readonly { groupId: string; titleKey: string; items: readonly RouteWithDisplayMeta[] }[],
) =>
  groups.map((group) => ({
    groupId: group.groupId,
    title: t(group.titleKey),
    children: group.items.map((route) => (
      <DashboardShortcutCard key={route} to={route} title={t(ROUTE_DISPLAY_META[route].labelKey)} variant="compact" />
    )),
  }));

export function SettingsPage() {
  const { t } = useTranslation();
  usePageTitle(t("userSettings.title"));
  const SettingsIcon = getRouteDisplayIcon(ROUTES.SETTINGS_ROOT);
  const settingsTone = getRouteDisplayTone(ROUTES.SETTINGS_ROOT);

  return (
    <DashboardPageTemplate
      header={{
        title: t("userSettings.title"),
        icon: SettingsIcon,
        iconClassName: settingsTone.icon,
        iconSurfaceClassName: settingsTone.surface,
      }}
    >
      <PageTemplateSection>
        <DashboardShortcutGroupList groups={buildShortcutGroups(t, SETTINGS_SHORTCUT_GROUPS)} />
      </PageTemplateSection>
      <PageTemplateSection className="border-t border-border/70 pt-5">
        <DashboardShortcutGroupList groups={buildShortcutGroups(t, SETTINGS_RELATED_SHORTCUT_GROUPS)} />
      </PageTemplateSection>
    </DashboardPageTemplate>
  );
}
