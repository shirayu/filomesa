import { useOptionalNotificationPort } from "@/hooks/notificationPort";
import type { NotificationSource } from "@/types/notifications";

export const useApiErrorHandler = (source: NotificationSource) => {
  const port = useOptionalNotificationPort();
  if (!port) throw new Error("Notification port is unavailable outside NotificationSystemProvider");
  return port.useApiErrorHandler(source);
};
