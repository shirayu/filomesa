import { useEffect } from "react";
import { useOptionalNotificationPort } from "@/hooks/useNotifications";
import { useUserSetting } from "@/hooks/useUserSetting";

/**
 * Pushes the notification_settings setting into NotificationSettingsProvider, which sits
 * above UserSettingProvider in the app-global NotificationProvider tree. Mount this once
 * inside UserSettingProvider (see ProtectedRoute/AdminRoute). Renders nothing.
 */
export const NotificationSettingsSync = () => {
  const { setting } = useUserSetting();
  const port = useOptionalNotificationPort();

  useEffect(() => {
    port?.setSettings(setting.settings.notifications.notification_settings);
  }, [port, setting.settings.notifications.notification_settings]);

  return null;
};
