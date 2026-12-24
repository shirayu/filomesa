import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router";
import { useLatestRef } from "@/hooks/useLatestRef";
import type { SessionId } from "@/types/semantic-types.gen";
import { createSessionDepartureCommand, type SessionDepartureCommand } from "./sessionDeparture";
import { useOptionalSessionDepartureManager } from "./sessionDepartureManager";

export const useChatSessionDeparture = (
  currentSessionId: SessionId | undefined,
  setCurrentSessionId: (sessionId: SessionId | undefined) => void,
) => {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const manager = useOptionalSessionDepartureManager();
  const currentSessionIdRef = useLatestRef(currentSessionId);
  const clearChatRef = useRef<() => void>(() => undefined);
  // Pages rendered without the manager own their command for the lifetime of the component.
  const [localCommand] = useState<SessionDepartureCommand | undefined>(() =>
    manager === null
      ? createSessionDepartureCommand({
          queryClient,
          getActiveSessionId: () => currentSessionIdRef.current,
          clearChat: () => clearChatRef.current(),
          setCurrentSessionId,
          navigate,
        })
      : undefined,
  );

  useEffect(() => {
    if (manager === null) return;
    return manager.registerOwner({
      clearChat: () => clearChatRef.current(),
      setCurrentSessionId,
    });
  }, [manager, setCurrentSessionId]);

  const departureCommand = manager?.command ?? localCommand;
  const onSessionGone = useCallback(
    (sessionId: SessionId) => {
      departureCommand?.(sessionId, "session-gone");
    },
    [departureCommand],
  );
  const registerClearChat = useCallback((clearChat: () => void) => {
    clearChatRef.current = clearChat;
  }, []);

  return { departureCommand, onSessionGone, registerClearChat };
};
