import type { ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { GlobalErrorNotificationProvider } from "./GlobalErrorNotificationProvider";
import { NotificationCenter } from "./NotificationCenter";
import { NotificationCenterProvider, useNotificationCenter } from "./NotificationCenterProvider";
import { NotificationPortAdapter } from "./NotificationPortAdapter";
import { NotificationProvider } from "./NotificationProvider";
import { NotificationSettingsProvider, useNotificationSettingsContext } from "./NotificationSettingsProvider";
import { QueryErrorNotificationProvider } from "./QueryErrorNotificationProvider";

const NotificationProviderWithCenter = ({ children }: { children: ReactNode }) => {
  const { t } = useTranslation();
  const { openDetail } = useNotificationCenter();
  const { settings } = useNotificationSettingsContext();

  return (
    <NotificationProvider
      onViewDetails={openDetail}
      viewDetailsLabel={t("notifications.center.viewDetails")}
      settings={settings}
    >
      <NotificationPortAdapter>
        <QueryErrorNotificationProvider>
          <GlobalErrorNotificationProvider>{children}</GlobalErrorNotificationProvider>
        </QueryErrorNotificationProvider>
      </NotificationPortAdapter>
      <NotificationCenter />
    </NotificationProvider>
  );
};

/**
 * Composes NotificationProvider (event/history store + toast adapter) with
 * NotificationCenterProvider (center open/expanded state) and NotificationSettingsProvider
 * (notification_settings setting, pushed in by NotificationSettingsSync once a user is
 * authenticated) so a toast's "View details" action opens the center modal with the item
 * expanded inline, and settings control toast/history behavior. The center is mounted once
 * here, app-wide, instead of per Sidebar.
 *
 * App.tsx mounts this provider outside of <Router>, so components rendered under it
 * (NotificationCenter and anything it opens) must not depend on react-router context
 * (Link, useNavigate, etc.) — use plain <a>/window.location instead.
 */
export const NotificationSystemProvider = ({ children }: { children: ReactNode }) => {
  return (
    <NotificationSettingsProvider>
      <NotificationCenterProvider>
        <NotificationProviderWithCenter>{children}</NotificationProviderWithCenter>
      </NotificationCenterProvider>
    </NotificationSettingsProvider>
  );
};
