import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useRef } from "react";
import { useNavigate } from "react-router";
import type { SessionId } from "@/types/semantic-types.gen";
import { useOptionalSessionDepartureManager } from "./sessionDepartureManager";
import { useSessionDepartureCommand } from "./useSessionDepartureCommand";

export const useChatSessionDeparture = (
  currentSessionId: SessionId | undefined,
  setCurrentSessionId: (sessionId: SessionId | undefined) => void,
) => {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const manager = useOptionalSessionDepartureManager();
  const clearChatRef = useRef<() => void>(() => undefined);
  // Used only by pages rendered without the manager.
  const localCommand = useSessionDepartureCommand({
    queryClient,
    getActiveSessionId: () => currentSessionId,
    clearChat: () => clearChatRef.current(),
    setCurrentSessionId,
    navigate,
  });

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
