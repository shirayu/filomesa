import { createContext, type ReactNode, useContext, useState } from "react";
import { USER_SETTING_DEFAULTS } from "@/types/api/contracts.gen";
import type { NotificationSettings } from "@/types/api/types.gen";

interface NotificationSettingsContextValue {
  settings: NotificationSettings;
  setSettings: (settings: NotificationSettings) => void;
}

const NotificationSettingsContext = createContext<NotificationSettingsContextValue | null>(null);

/**
 * Holds the notification_settings setting so NotificationProvider (mounted app-wide,
 * outside UserSettingProvider) can read it. ProtectedRoute/AdminRoute mount a
 * NotificationSettingsSync inside UserSettingProvider to push setting changes here.
 */
export const NotificationSettingsProvider = ({ children }: { children: ReactNode }) => {
  const [settings, setSettings] = useState<NotificationSettings>(
    USER_SETTING_DEFAULTS.settings.notifications.notification_settings,
  );

  return (
    <NotificationSettingsContext.Provider value={{ settings, setSettings }}>
      {children}
    </NotificationSettingsContext.Provider>
  );
};

export const useNotificationSettingsContext = (): NotificationSettingsContextValue => {
  const ctx = useContext(NotificationSettingsContext);
  if (!ctx) {
    throw new Error("useNotificationSettingsContext must be used within a NotificationSettingsProvider");
  }
  return ctx;
};

export const useOptionalNotificationSettingsContext = () => useContext(NotificationSettingsContext);
