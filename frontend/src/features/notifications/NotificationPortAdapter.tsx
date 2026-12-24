import { type ReactNode, useMemo } from "react";
import { NotificationPortProvider } from "@/hooks/notificationPort";
import { useChatNotificationScope } from "./chatNotificationScope";
import { useNotificationActions } from "./NotificationProvider";
import { useNotificationSettingsContext } from "./NotificationSettingsProvider";
import { normalizeError, useApiErrorHandler } from "./useApiErrorHandler";

export const NotificationPortAdapter = ({ children }: { children: ReactNode }) => {
  const actions = useNotificationActions();
  const { setSettings } = useNotificationSettingsContext();
  const value = useMemo(
    // biome-ignore lint/nursery/useReactCompiler: hooks are injected through the composition port and stay the same for its lifetime
    () => ({ actions, useApiErrorHandler, useChatNotificationScope, setSettings, normalizeError }),
    [actions, setSettings],
  );
  return <NotificationPortProvider value={value}>{children}</NotificationPortProvider>;
};
