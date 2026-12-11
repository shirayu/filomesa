import type { QueryClient } from "@tanstack/react-query";
import { useCallback } from "react";
import { triggerChatHistoryReconciliation } from "@/features/chat/sessions/chatHistoryReconciliationTrigger";
import type { SaveSessionResult } from "@/features/chat/sessions/chatSessionService";
import {
  invalidateWorkflowExecutionHistoryCache,
  syncCanonicalHistoryCache,
} from "@/features/chat/sessions/sessionCacheSync";
import type { SessionId } from "@/types/semantic-types.gen";

export const useSavedSessionCacheSync = (
  queryClient: QueryClient,
  currentSessionId: SessionId | undefined,
): ((result: SaveSessionResult) => void) =>
  useCallback(
    (result) => {
      syncCanonicalHistoryCache(queryClient, result, currentSessionId, { markLocalPresentation: true });
      invalidateWorkflowExecutionHistoryCache(queryClient, result, currentSessionId);
      const savedSessionId = result?.session?.id ?? currentSessionId;
      if (savedSessionId) {
        void triggerChatHistoryReconciliation(queryClient, savedSessionId, "mutation-completion");
      }
    },
    [currentSessionId, queryClient],
  );
