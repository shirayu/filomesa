import { useTranslation } from "react-i18next";
import { DetailPageTemplate } from "@/components/layout/page-templates";
import { KeyboardShortcutsContent } from "@/components/layout/sidebar/KeyboardShortcutsContent";
import { getRouteDisplayIcon, getRouteDisplayTone } from "@/constants/route-meta";
import { ROUTES } from "@/constants/routes.gen";
import { usePageTitle } from "@/hooks/usePageTitle";

/**
 * Fixed page counterpart of the Keyboard shortcuts modal. Renders the same
 * KeyboardShortcutsContent so the shortcut table is not duplicated between the modal
 * (opened from the sidebar or Ctrl/Cmd+/) and this page.
 */
export const KeyboardShortcutsPage = () => {
  const { t } = useTranslation();
  usePageTitle(t("chat.shortcuts.title"));
  const ShortcutsIcon = getRouteDisplayIcon(ROUTES.KEYBOARD_SHORTCUTS);
  const shortcutsTone = getRouteDisplayTone(ROUTES.KEYBOARD_SHORTCUTS);

  return (
    <DetailPageTemplate
      header={{
        title: t("chat.shortcuts.title"),
        icon: ShortcutsIcon,
        iconClassName: shortcutsTone.icon,
        iconSurfaceClassName: shortcutsTone.surface,
      }}
    >
      <KeyboardShortcutsContent />
    </DetailPageTemplate>
  );
};
