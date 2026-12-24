import { useOptionalNotificationPort } from "@/hooks/notificationPort";
import type { NotificationSource } from "@/types/notifications";

export const useApiErrorHandler = (source: NotificationSource) => {
  const port = useOptionalNotificationPort();
  if (!port) throw new Error("Notification port is unavailable outside NotificationSystemProvider");
  // biome-ignore lint/nursery/useReactCompiler: hooks are injected through the composition port and stay the same for its lifetime
  return port.useApiErrorHandler(source);
};
