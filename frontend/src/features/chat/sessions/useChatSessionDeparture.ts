import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useRef } from "react";
import { useNavigate } from "react-router";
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
  const currentSessionIdRef = useRef(currentSessionId);
  currentSessionIdRef.current = currentSessionId;
  const clearChatRef = useRef<() => void>(() => undefined);
  const departureRef = useRef<SessionDepartureCommand | null>(null);
  if (departureRef.current === null && manager === null) {
    departureRef.current = createSessionDepartureCommand({
      queryClient,
      getActiveSessionId: () => currentSessionIdRef.current,
      clearChat: () => clearChatRef.current(),
      setCurrentSessionId,
      navigate,
    });
  }

  useEffect(() => {
    if (manager === null) return;
    return manager.registerOwner({
      clearChat: () => clearChatRef.current(),
      setCurrentSessionId,
    });
  }, [manager, setCurrentSessionId]);

  const departureCommand = manager?.command ?? departureRef.current ?? undefined;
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
