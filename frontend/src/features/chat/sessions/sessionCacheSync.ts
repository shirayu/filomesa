import type { QueryClient } from "@tanstack/react-query";
import { CACHE_KEYS } from "@/constants/cache";
import type { SessionId } from "@/types/semantic-types.gen";
import type { ChatHistoryResponse } from "./chatHistoryQueryTypes";
import type { SaveSessionResult } from "./chatSessionService";
import { registerLocalCanonicalHistorySync } from "./localCanonicalHistorySync";

interface SyncCanonicalHistoryCacheOptions {
  readonly markLocalPresentation?: boolean;
}

export const isChatHistoryAtLeastAsFresh = (candidate: ChatHistoryResponse, current: ChatHistoryResponse): boolean => {
  const candidateGeneration = candidate.runtime_history.settlement_generation;
  const currentGeneration = current.runtime_history.settlement_generation;
  if (candidateGeneration !== currentGeneration) {
    return candidateGeneration > currentGeneration;
  }
  return candidate.runtime_history.revision >= current.runtime_history.revision;
};

export const syncCanonicalHistoryCache = (
  queryClient: QueryClient,
  result: SaveSessionResult,
  currentSessionId: SessionId | undefined,
  options: SyncCanonicalHistoryCacheOptions = {},
) => {
  const syncedSessionId = result?.session?.id ?? currentSessionId;
  if (!syncedSessionId || !result?.saved_messages) {
    return;
  }

  const existingHistory = queryClient.getQueryData<ChatHistoryResponse>(CACHE_KEYS.CHAT_HISTORY(syncedSessionId));
  const syncedSession = result?.session ?? existingHistory?.session;
  if (!syncedSession || !existingHistory?.runtime_history) {
    return;
  }
  if (syncedSession.revision < existingHistory.runtime_history.revision) {
    return;
  }

  const nextHistory: ChatHistoryResponse = {
    export_info: existingHistory?.export_info ?? {
      format_version: existingHistory.export_info.format_version,
      exported_at: new Date().toISOString(),
    },
    session: syncedSession,
    runtime_history: {
      ...existingHistory.runtime_history,
      session_id: syncedSession.id,
      revision: syncedSession.revision,
      messages: result.saved_messages,
    },
    workflow_execution_history: existingHistory?.workflow_execution_history ?? { entries: [], next_cursor: null },
  };
  queryClient.setQueryData<ChatHistoryResponse>(CACHE_KEYS.CHAT_HISTORY(syncedSessionId), nextHistory);
  if (options.markLocalPresentation) {
    registerLocalCanonicalHistorySync(syncedSessionId, nextHistory.runtime_history);
  }
};

export const invalidateWorkflowExecutionHistoryCache = (
  queryClient: QueryClient,
  result: SaveSessionResult,
  currentSessionId: SessionId | undefined,
) => {
  const syncedSessionId = result?.session?.id ?? currentSessionId;
  if (!syncedSessionId) {
    return;
  }

  void queryClient.invalidateQueries({
    queryKey: CACHE_KEYS.WORKFLOW_EXECUTION_HISTORY_BASE(syncedSessionId),
  });
};
