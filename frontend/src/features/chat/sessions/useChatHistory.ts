import { useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import { useTranslation } from "react-i18next";
import { CACHE_KEYS } from "@/constants/cache";
import { isSessionGoneError } from "@/hooks/api/sessionReadError";
import { useApiQuery } from "@/hooks/api/useApiQuery";
import type { SessionId } from "@/types/semantic-types.gen";
import type { ChatHistoryResponse } from "./chatHistoryQueryTypes";
import { consumePendingReconciliationTrigger } from "./chatHistoryReconciliationTrigger";
import { chatSessionService } from "./chatSessionService";
import { isChatHistoryAtLeastAsFresh } from "./sessionCacheSync";

export const useChatHistory = (sessionId: SessionId | null, onSessionGone?: (sessionId: SessionId) => void) => {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const query = useApiQuery<ChatHistoryResponse>({
    failurePolicy: {
      kind: "notify",
      source: "chat",
      operationMessage: t("chat.sessions.loadError"),
      dedupeScope: "chat-history-load",
    },
    authRecoveryPolicy: { mode: "authenticated-only" },
    queryKey: sessionId ? CACHE_KEYS.CHAT_HISTORY(sessionId) : ["chat", "history", "none"],
    queryFn: async (signal) => {
      if (!sessionId) {
        throw new Error("Session ID is required");
      }
      const trigger = consumePendingReconciliationTrigger(sessionId);
      try {
        const data = await chatSessionService.getChatHistory(sessionId, {
          signal,
          reconciliationTriggerReason: trigger.reason,
          onPersistedActionOutcome: trigger.onPersistedActionOutcome,
        });
        if (!data) {
          trigger.onPersistedActionOutcome?.({ status: signal?.aborted ? "aborted" : "failed" });
          throw new Error("Failed to fetch chat history");
        }
        const currentData = queryClient.getQueryData<ChatHistoryResponse>(CACHE_KEYS.CHAT_HISTORY(sessionId));
        return currentData && isChatHistoryAtLeastAsFresh(currentData, data) ? currentData : data;
      } catch (error) {
        trigger.onPersistedActionOutcome?.(signal?.aborted ? { status: "aborted" } : { status: "failed", error });
        throw error;
      }
    },
    enabled: !!sessionId,
    retry: false,
    meta: { sessionReadErrorPolicy: "depart" },
  });

  useEffect(() => {
    if (sessionId && query.error && isSessionGoneError(query.error)) {
      onSessionGone?.(sessionId);
    }
  }, [onSessionGone, query.error, sessionId]);

  return query;
};
