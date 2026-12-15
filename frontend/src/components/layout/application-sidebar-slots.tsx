import { createContext, type ReactNode, useContext } from "react";
import type { SessionId } from "@/types/semantic-types.gen";

export interface SessionSidebarItemProps {
  maxItems: number;
  onNavigate?: () => void;
  departureCommand?: (sessionId: SessionId, reason: "session-gone") => void;
  onOverlayOpenChange?: (overlayKey: string, open: boolean) => void;
}

export interface QuickActionSidebarProps {
  onNavigate?: () => void;
  collapsed: boolean;
}

export interface ApplicationSidebarSlots {
  notificationBell?: ReactNode;
  departureCommand?: (sessionId: SessionId, reason: "session-gone") => void;
  renderSessionList?: (props: SessionSidebarItemProps) => ReactNode;
  renderQuickActions?: (props: QuickActionSidebarProps) => ReactNode;
}

const ApplicationSidebarSlotsContext = createContext<ApplicationSidebarSlots>({});

export const ApplicationSidebarSlotsProvider = ({
  value,
  children,
}: {
  value: ApplicationSidebarSlots;
  children: ReactNode;
}) => <ApplicationSidebarSlotsContext.Provider value={value}>{children}</ApplicationSidebarSlotsContext.Provider>;

export const useApplicationSidebarSlots = () => useContext(ApplicationSidebarSlotsContext);
