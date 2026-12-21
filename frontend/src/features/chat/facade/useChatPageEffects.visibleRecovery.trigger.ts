import type { QueryClient } from "@tanstack/react-query";
import {
  triggerChatHistoryReconciliation,
  triggerVisibleChatHistoryReconciliation,
} from "@/features/chat/sessions/chatHistoryReconciliationTrigger";
import type { SessionId } from "@/types/semantic-types.gen";

export const triggerVisibleHistoryRecovery = (
  queryClient: QueryClient,
  sessionId: SessionId,
  reason: "visible" | "local-stream",
): Promise<void> =>
  reason === "local-stream"
    ? triggerChatHistoryReconciliation(queryClient, sessionId, reason)
    : triggerVisibleChatHistoryReconciliation(queryClient, sessionId);
