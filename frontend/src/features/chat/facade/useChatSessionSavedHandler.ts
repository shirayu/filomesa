import type { QueryClient } from "@tanstack/react-query";
import { useCallback } from "react";
import type { useNavigate } from "react-router";
import { CACHE_KEYS } from "@/constants/cache";
import { ROUTES } from "@/constants/routes.gen";
import type { SaveSessionResult } from "@/features/chat/sessions/chatSessionService";
import type { SessionId } from "@/types/semantic-types.gen";
import { useSavedSessionCacheSync } from "./useSavedSessionCacheSync";

export const useChatSessionSavedHandler = ({
  currentSessionId,
  navigate,
  onSessionPromoted,
  queryClient,
  setCurrentSessionId,
}: {
  currentSessionId: SessionId | undefined;
  navigate: ReturnType<typeof useNavigate>;
  onSessionPromoted?: (id: SessionId) => void;
  queryClient: QueryClient;
  setCurrentSessionId: (id: SessionId | undefined) => void;
}) => {
  const syncSavedSession = useSavedSessionCacheSync(queryClient, currentSessionId);
  return useCallback(
    (result: SaveSessionResult) => {
      syncSavedSession(result);
      void queryClient.invalidateQueries({ queryKey: CACHE_KEYS.CHAT_SESSIONS });
      const savedSessionId = result?.session?.id;
      if (!currentSessionId && savedSessionId) {
        onSessionPromoted?.(savedSessionId);
        setCurrentSessionId(savedSessionId);
        void navigate(`${ROUTES.CHAT}/${savedSessionId}`, { replace: false });
      }
    },
    [currentSessionId, navigate, onSessionPromoted, queryClient, setCurrentSessionId, syncSavedSession],
  );
};
