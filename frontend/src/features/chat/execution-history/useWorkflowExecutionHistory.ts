import { useMemo } from "react";
import { CACHE_KEYS } from "@/constants/cache";
import { useChatHistory } from "@/features/chat/sessions/useChatHistory";
import { useApiInfiniteQuery } from "@/hooks/api/useApiInfiniteQuery";
import type { SessionId } from "@/types/semantic-types.gen";
import {
  DEFAULT_WORKFLOW_EXECUTION_HISTORY_LIMIT,
  listWorkflowExecutionHistory,
  type WorkflowExecutionHistory,
  type WorkflowExecutionHistoryFilters,
  type WorkflowExecutionLogEntry,
} from "./usecases";

interface UseWorkflowExecutionHistoryOptions {
  sessionId: SessionId | null;
  isTempMode: boolean;
  limit?: number;
  filters?: WorkflowExecutionHistoryFilters;
}

export const useWorkflowExecutionHistory = ({
  sessionId,
  isTempMode,
  limit = DEFAULT_WORKFLOW_EXECUTION_HISTORY_LIMIT,
  filters,
}: UseWorkflowExecutionHistoryOptions) => {
  const normalizedFilters = useMemo(
    () => ({
      ...(filters?.status ? { status: filters.status } : {}),
      ...(filters?.workflowId ? { workflowId: filters.workflowId } : {}),
      ...(filters?.runId
        ? {
            runId: filters.runId,
          }
        : {}),
    }),
    [filters?.runId, filters?.status, filters?.workflowId],
  );

  const enabled = Boolean(sessionId) && !isTempMode;
  const hasFilters = Object.keys(normalizedFilters).length > 0;
  const historyQuery = useChatHistory(enabled && !hasFilters ? sessionId : null);
  const initialExecutionHistory = historyQuery.data?.workflow_execution_history ?? undefined;
  const queryFilters = { ...normalizedFilters, limit };
  const query = useApiInfiniteQuery<WorkflowExecutionHistory, Error>({
    failurePolicy: { kind: "handled" },
    authRecoveryPolicy: { mode: "authenticated-only" },
    queryKey: sessionId
      ? CACHE_KEYS.WORKFLOW_EXECUTION_HISTORY(sessionId, queryFilters)
      : (["workflow", "execution-history", "none", queryFilters] as const),
    initialPageParam: undefined,
    initialData:
      !hasFilters && initialExecutionHistory
        ? {
            pageParams: [undefined],
            pages: [initialExecutionHistory],
          }
        : undefined,
    queryFn: (pageParam, signal) => {
      if (!sessionId) {
        throw new Error("Session ID is required");
      }
      return listWorkflowExecutionHistory({
        sessionId,
        signal,
        cursor: typeof pageParam === "string" ? pageParam : undefined,
        limit,
        ...normalizedFilters,
      });
    },
    getNextPageParam: (lastPage) => lastPage.next_cursor ?? undefined,
    enabled: enabled && (hasFilters || !initialExecutionHistory),
  });

  const entries = useMemo<WorkflowExecutionLogEntry[]>(
    () => query.data?.pages.flatMap((page) => page.entries) ?? [],
    [query.data],
  );
  const lastPage = query.data?.pages[query.data.pages.length - 1];

  return {
    ...query,
    entries,
    nextCursor: lastPage?.next_cursor ?? null,
    isLoading: historyQuery.isLoading || query.isLoading,
    isError: historyQuery.isError || query.isError,
    error: query.error ?? historyQuery.error ?? null,
    refetch: async () => {
      if (!hasFilters) {
        await historyQuery.refetch();
      }
      return query.refetch();
    },
  };
};
