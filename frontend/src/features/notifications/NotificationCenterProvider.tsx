import { createContext, type ReactNode, useCallback, useContext, useMemo, useState } from "react";

interface NotificationCenterContextValue {
  isCenterOpen: boolean;
  openCenter: () => void;
  closeCenter: () => void;
  setCenterOpen: (open: boolean) => void;
  /** History item key expanded inline in the center list, or null if none is expanded. */
  expandedItemKey: string | null;
  setExpandedItemKey: (key: string | null) => void;
  /** Opens the center (modal or fixed page content) with the given item expanded. */
  openDetail: (key: string) => void;
}

const NotificationCenterContext = createContext<NotificationCenterContextValue | null>(null);

export const NotificationCenterProvider = ({ children }: { children: ReactNode }) => {
  const [isCenterOpen, setCenterOpen] = useState(false);
  const [expandedItemKey, setExpandedItemKey] = useState<string | null>(null);

  const openCenter = useCallback(() => setCenterOpen(true), []);
  const closeCenter = useCallback(() => setCenterOpen(false), []);
  const openDetail = useCallback((key: string) => {
    setCenterOpen(true);
    setExpandedItemKey(key);
  }, []);

  const value = useMemo<NotificationCenterContextValue>(
    () => ({
      isCenterOpen,
      openCenter,
      closeCenter,
      setCenterOpen,
      expandedItemKey,
      setExpandedItemKey,
      openDetail,
    }),
    [isCenterOpen, openCenter, closeCenter, expandedItemKey, openDetail],
  );

  return <NotificationCenterContext.Provider value={value}>{children}</NotificationCenterContext.Provider>;
};

export const useNotificationCenter = (): NotificationCenterContextValue => {
  const ctx = useContext(NotificationCenterContext);
  if (!ctx) {
    throw new Error("useNotificationCenter must be used within a NotificationCenterProvider");
  }
  return ctx;
};
