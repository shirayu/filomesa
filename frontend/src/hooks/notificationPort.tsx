import { createContext, type ReactNode, useContext } from "react";
import type { NotificationPort } from "@/types/notifications";

const NotificationPortContext = createContext<NotificationPort | null>(null);

export const NotificationPortProvider = ({ value, children }: { value: NotificationPort; children: ReactNode }) => (
  <NotificationPortContext.Provider value={value}>{children}</NotificationPortContext.Provider>
);

export const useOptionalNotificationPort = () => useContext(NotificationPortContext);
