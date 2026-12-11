import { useEffect } from "react";
import { useTranslation } from "react-i18next";
import { CACHE_KEYS } from "@/constants/cache";
import { isSessionGoneError } from "@/hooks/api/sessionReadError";
import { useApiQuery } from "@/hooks/api/useApiQuery";
import type { ChatSessionResponse, HttpValidationError } from "@/types/api/types.gen";
import type { SessionId } from "@/types/semantic-types.gen";
import { chatSessionService } from "./chatSessionService";

export const useChatSessionMeta = (
  sessionId: SessionId | undefined,
  onSessionGone?: (sessionId: SessionId) => void,
) => {
  const { t } = useTranslation();

  const query = useApiQuery<ChatSessionResponse | undefined, HttpValidationError>({
    failurePolicy: {
      kind: "notify",
      source: "chat",
      operationMessage: t("chat.sessions.loadError"),
      dedupeScope: "chat-session-meta-load",
    },
    authRecoveryPolicy: { mode: "authenticated-only" },
    queryKey: sessionId ? CACHE_KEYS.CHAT_SESSION_META(sessionId) : CACHE_KEYS.CHAT_SESSION_META_NONE,
    queryFn: (signal) => {
      if (!sessionId) {
        throw new Error("Session ID is required to fetch session metadata");
      }
      return chatSessionService.getChatSessionMetadata(sessionId, signal);
    },
    enabled: !!sessionId,
    meta: { sessionReadErrorPolicy: "depart" },
  });

  useEffect(() => {
    if (sessionId && query.error && isSessionGoneError(query.error)) {
      onSessionGone?.(sessionId);
    }
  }, [onSessionGone, query.error, sessionId]);

  return query;
};
