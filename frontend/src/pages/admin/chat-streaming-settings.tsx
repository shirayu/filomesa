import { useTranslation } from "react-i18next";
import { AdminSettingsPageTemplate } from "@/components/layout/admin-settings-page-template";
import { getRouteDisplayCategory, getRouteDisplayIcon } from "@/constants/route-meta";
import { ROUTES } from "@/constants/routes.gen";
import { VISUAL_CATEGORIES } from "@/constants/visual-categories";
import { AdminChatStreamingSettingsForm } from "@/features/settings/admin/components/AdminChatStreamingSettingsForm";
import { usePageTitle } from "@/hooks/usePageTitle";

export function AdminChatStreamingSettingsPage() {
  const { t } = useTranslation();
  const title = t("admin.dashboard.shortcuts.items.chatStreamingSettings");
  usePageTitle(title);
  const category = getRouteDisplayCategory(ROUTES.ADMIN_CHAT_STREAMING_SETTINGS);
  const tone = VISUAL_CATEGORIES[category].tone;
  const RouteIcon = getRouteDisplayIcon(ROUTES.ADMIN_CHAT_STREAMING_SETTINGS);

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
        <AdminChatStreamingSettingsForm
          settings={settings}
          onEditSuccess={onEditSuccess}
          setPageFormActions={setPageFormActions}
          category={category}
        />
      )}
    </AdminSettingsPageTemplate>
  );
}
