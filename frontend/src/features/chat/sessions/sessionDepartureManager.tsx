import { useQueryClient } from "@tanstack/react-query";
import { createContext, type ReactNode, useCallback, useContext, useMemo, useRef } from "react";
import { matchPath, useLocation, useNavigate } from "react-router";
import { ROUTES } from "@/constants/routes.gen";
import { parseSessionId, type SessionId } from "@/types/semantic-types.gen";
import type { SessionDepartureCommand } from "./sessionDeparture";
import { useSessionDepartureCommand } from "./useSessionDepartureCommand";

export interface SessionDepartureOwner {
  clearChat: () => void;
  setCurrentSessionId: (sessionId: SessionId | undefined) => void;
}

interface SessionDepartureManagerValue {
  command: SessionDepartureCommand;
  registerOwner: (owner: SessionDepartureOwner) => () => void;
}

const SessionDepartureManagerContext = createContext<SessionDepartureManagerValue | null>(null);

const resolveActiveRouteSessionId = (pathname: string): SessionId | undefined => {
  const routeMatch = matchPath(`${ROUTES.CHAT}/:id`, pathname);
  if (!routeMatch) return undefined;

  try {
    return parseSessionId(routeMatch.params.id ?? "");
  } catch {
    return undefined;
  }
};

export const SessionDepartureProvider = ({ children }: { children: ReactNode }) => {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const routeSessionId = resolveActiveRouteSessionId(pathname);
  const ownerRef = useRef<SessionDepartureOwner | null>(null);
  const command = useSessionDepartureCommand({
    queryClient,
    getActiveSessionId: () => routeSessionId,
    clearChat: () => ownerRef.current?.clearChat(),
    setCurrentSessionId: (sessionId) => ownerRef.current?.setCurrentSessionId(sessionId),
    navigate,
  });

  const registerOwner = useCallback((owner: SessionDepartureOwner) => {
    const previousOwner = ownerRef.current;
    ownerRef.current = owner;
    return () => {
      if (ownerRef.current === owner) {
        ownerRef.current = previousOwner;
      }
    };
  }, []);

  const value = useMemo(() => ({ command, registerOwner }), [command, registerOwner]);
  return <SessionDepartureManagerContext.Provider value={value}>{children}</SessionDepartureManagerContext.Provider>;
};

export const useOptionalSessionDepartureManager = (): SessionDepartureManagerValue | null =>
  useContext(SessionDepartureManagerContext);
