import { useQueryClient } from "@tanstack/react-query";
import { createContext, type ReactNode, useCallback, useContext, useMemo, useRef } from "react";
import {
  matchPath,
  type NavigateFunction,
  type NavigateOptions,
  type To,
  useLocation,
  useNavigate,
} from "react-router";
import { ROUTES } from "@/constants/routes.gen";
import { parseSessionId, type SessionId } from "@/types/semantic-types.gen";
import { createSessionDepartureCommand, type SessionDepartureCommand } from "./sessionDeparture";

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
  const routeSessionIdRef = useRef(routeSessionId);
  routeSessionIdRef.current = routeSessionId;
  const navigateRef = useRef(navigate);
  navigateRef.current = navigate;
  const ownerRef = useRef<SessionDepartureOwner | null>(null);
  const stableNavigate = useCallback<NavigateFunction>(
    ((to: To | number, options?: NavigateOptions) =>
      typeof to === "number" ? navigateRef.current(to) : navigateRef.current(to, options)) as NavigateFunction,
    [],
  );

  const command = useMemo(
    () =>
      createSessionDepartureCommand({
        queryClient,
        getActiveSessionId: () => routeSessionIdRef.current,
        clearChat: () => ownerRef.current?.clearChat(),
        setCurrentSessionId: (sessionId) => ownerRef.current?.setCurrentSessionId(sessionId),
        navigate: stableNavigate,
      }),
    [queryClient, stableNavigate],
  );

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
