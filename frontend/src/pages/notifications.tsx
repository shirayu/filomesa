import { useTranslation } from "react-i18next";
import { PAGE_LAYOUT } from "@/components/layout/layout-tokens";
import { DetailPageTemplate, PageTemplateSection } from "@/components/layout/page-templates";
import { getRouteDisplayIcon, getRouteDisplayTone } from "@/constants/route-meta";
import { ROUTES } from "@/constants/routes.gen";
import { NotificationCenterContent } from "@/features/notifications/NotificationCenter";
import { usePageTitle } from "@/hooks/usePageTitle";

/**
 * Fixed page counterpart of the Notifications modal. Renders the same
 * NotificationCenterContent so the notification list, filters, and test popover are not
 * duplicated between the modal and this page.
 */
export const NotificationsPage = () => {
  const { t } = useTranslation();
  usePageTitle(t("notifications.center.title"));
  const NotificationsIcon = getRouteDisplayIcon(ROUTES.NOTIFICATIONS);
  const notificationsTone = getRouteDisplayTone(ROUTES.NOTIFICATIONS);

  return (
    <DetailPageTemplate
      header={{
        title: t("notifications.center.title"),
        icon: NotificationsIcon,
        iconClassName: notificationsTone.icon,
        iconSurfaceClassName: notificationsTone.surface,
      }}
    >
      <PageTemplateSection className={PAGE_LAYOUT.widths.readable}>
        <NotificationCenterContent />
      </PageTemplateSection>
    </DetailPageTemplate>
  );
};
