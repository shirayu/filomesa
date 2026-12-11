import { useOptionalNotificationPort } from "@/hooks/notificationPort";
import type { NotificationActions, NotificationPort } from "@/types/notifications";

export { NotificationPortProvider, useOptionalNotificationPort } from "@/hooks/notificationPort";

const useNotificationPort = (): NotificationPort => {
  const port = useOptionalNotificationPort();
  if (!port) throw new Error("Notification port is unavailable outside NotificationSystemProvider");
  return port;
};

export const useNotificationActions = (): NotificationActions => useNotificationPort().actions;
export const useOptionalNotificationActions = (): NotificationActions | null =>
  useOptionalNotificationPort()?.actions ?? null;
export const useChatNotificationScope = () => useNotificationPort().useChatNotificationScope();
