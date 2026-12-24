import { useCallback, useRef } from "react";
import type { NavigateFunction, NavigateOptions, To } from "react-router";
import { useLatestRef } from "@/hooks/useLatestRef";
import {
  createSessionDepartureCommand,
  type SessionDepartureCommand,
  type SessionDepartureEffectPort,
} from "./sessionDeparture";

/**
 * A departure command with a stable identity and one dedupe history per component. It is created on
 * first use and always acts through the port of the latest committed render.
 */
export const useSessionDepartureCommand = (port: SessionDepartureEffectPort): SessionDepartureCommand => {
  const portRef = useLatestRef(port);
  const commandRef = useRef<SessionDepartureCommand | null>(null);

  return useCallback(
    (sessionId, reason) => {
      commandRef.current ??= createSessionDepartureCommand({
        queryClient: portRef.current.queryClient,
        getActiveSessionId: () => portRef.current.getActiveSessionId(),
        clearChat: () => portRef.current.clearChat(),
        setCurrentSessionId: (nextSessionId) => portRef.current.setCurrentSessionId(nextSessionId),
        navigate: ((to: To | number, options?: NavigateOptions) =>
          typeof to === "number"
            ? portRef.current.navigate(to)
            : portRef.current.navigate(to, options)) as NavigateFunction,
      });
      commandRef.current(sessionId, reason);
    },
    // biome-ignore lint/nursery/useReactCompiler: the listed value is stable, and useExhaustiveDependencies requires listing it
    [portRef],
  );
};
