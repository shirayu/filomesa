import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CACHE_KEYS } from "@/constants/cache";
import { useChatHistory } from "@/features/chat/sessions/useChatHistory";
import { buildSessionId, buildWorkflowId } from "@/test/utils/semantic-type-builders";
import type { WorkflowExecutionLogEntryResponse } from "@/types/api/types.gen";
import { trustedWorkflowRunId } from "@/types/semantic-types.gen";
import { listWorkflowExecutionHistory } from "./usecases";
import { useWorkflowExecutionHistory } from "./useWorkflowExecutionHistory";

vi.mock("./usecases", async (importOriginal) => {
  const mod = await importOriginal<typeof import("./usecases")>();
  return {
    ...mod,
    listWorkflowExecutionHistory: vi.fn(),
  };
});

vi.mock("@/features/chat/sessions/useChatHistory", () => ({
  useChatHistory: vi.fn(),
}));

const SESSION_ID = buildSessionId();

const createEntry = (executionId: string) =>
  ({
    execution_record: {
      execution_id: executionId,
      session_id: buildSessionId(),
      run_id: trustedWorkflowRunId(`run-${executionId}`),
      workflow_id: buildWorkflowId(),
      event_id: `event-${executionId}`,
      trigger: "trigger.chat.before_stream_start",
      emission_index: 0,
      status: "completed",
      started_at: "2024-01-01T00:00:00Z",
      ended_at: "2024-01-01T00:00:01Z",
      error_code: null,
      summary: null,
    },
    step_records: [],
  }) satisfies WorkflowExecutionLogEntryResponse;

const createWrapper = () => {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
    },
  });

  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  );
};

describe("useWorkflowExecutionHistory", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    const mockedHistory: ReturnType<typeof useChatHistory> = {
      data: undefined,
      dataUpdatedAt: 0,
      errorUpdateCount: 0,
      errorUpdatedAt: 0,
      failureCount: 0,
      failureReason: null,
      fetchStatus: "idle",
      isEnabled: false,
      isFetched: false,
      isFetchedAfterMount: false,
      isFetching: false,
      isInitialLoading: false,
      isLoading: false,
      isError: false,
      isLoadingError: false,
      isPending: true,
      isPlaceholderData: false,
      isRefetchError: false,
      isRefetching: false,
      isStale: false,
      isSuccess: false,
      isPaused: false,
      status: "pending",
      error: null,
      refetch: vi.fn(),
    };
    vi.mocked(useChatHistory).mockReturnValue(mockedHistory);
  });

  it("fetches paginated history and flattens entries", async () => {
    vi.mocked(listWorkflowExecutionHistory)
      .mockResolvedValueOnce({ entries: [createEntry("exec-1")], next_cursor: "cursor-1" })
      .mockResolvedValueOnce({ entries: [createEntry("exec-2")], next_cursor: null });

    const { result } = renderHook(
      () => useWorkflowExecutionHistory({ sessionId: SESSION_ID, isTempMode: false, limit: 10 }),
      { wrapper: createWrapper() },
    );

    await waitFor(() => {
      expect(result.current.isSuccess).toBe(true);
    });

    expect(result.current.entries.map((entry) => entry.execution_record.execution_id)).toEqual(["exec-1"]);
    expect(vi.mocked(listWorkflowExecutionHistory)).toHaveBeenCalledWith({
      sessionId: buildSessionId(),
      signal: expect.any(AbortSignal),
      cursor: undefined,
      limit: 10,
    });

    await act(async () => {
      await result.current.fetchNextPage();
    });

    await waitFor(() => {
      expect(result.current.entries).toHaveLength(2);
    });

    expect(result.current.entries.map((entry) => entry.execution_record.execution_id)).toEqual(["exec-1", "exec-2"]);
    expect(vi.mocked(listWorkflowExecutionHistory)).toHaveBeenNthCalledWith(2, {
      sessionId: buildSessionId(),
      signal: expect.any(AbortSignal),
      cursor: "cursor-1",
      limit: 10,
    });
  });

  it("does not fetch in temp mode", async () => {
    renderHook(() => useWorkflowExecutionHistory({ sessionId: SESSION_ID, isTempMode: true }), {
      wrapper: createWrapper(),
    });

    await waitFor(() => {
      expect(vi.mocked(listWorkflowExecutionHistory)).not.toHaveBeenCalled();
    });
  });

  it("uses the session base key plus filters for the execution history query", async () => {
    vi.mocked(listWorkflowExecutionHistory).mockResolvedValueOnce({
      entries: [createEntry("exec-1")],
      next_cursor: null,
    });

    const queryClient = new QueryClient({
      defaultOptions: {
        queries: { retry: false },
      },
    });
    const wrapper = ({ children }: { children: ReactNode }) => (
      <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
    );

    renderHook(
      () =>
        useWorkflowExecutionHistory({
          sessionId: SESSION_ID,
          isTempMode: false,
          limit: 10,
          filters: { status: "completed", workflowId: buildWorkflowId() },
        }),
      { wrapper },
    );

    await waitFor(() => {
      expect(vi.mocked(listWorkflowExecutionHistory)).toHaveBeenCalledTimes(1);
    });

    expect(queryClient.getQueryCache().getAll()[0]?.queryKey).toEqual(
      CACHE_KEYS.WORKFLOW_EXECUTION_HISTORY(SESSION_ID, {
        limit: 10,
        status: "completed",
        workflowId: buildWorkflowId(),
      }),
    );
  });
});
