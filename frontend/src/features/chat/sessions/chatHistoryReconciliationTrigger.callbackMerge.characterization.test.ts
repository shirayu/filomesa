import { QueryClient } from "@tanstack/react-query";
import { renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { buildSessionId } from "@/test/utils/semantic-type-builders";
import { triggerChatHistoryReconciliation } from "./chatHistoryReconciliationTrigger";
import { useChatHistory } from "./useChatHistory";

/** Production query-path proof for reconciliation episode subscriber settlement. */

type TestQueryConfig = {
  queryKey: unknown;
  enabled: boolean;
  retry?: boolean;
  queryFn: () => Promise<unknown>;
};
const mockUseApiQuery = vi.fn<(config: TestQueryConfig) => unknown>();
vi.mock("@/hooks/api/useApiQuery", () => ({
  useApiQuery: (config: TestQueryConfig) => mockUseApiQuery(config),
}));

const mockGetChatHistory = vi.fn();
vi.mock("./chatSessionService", () => ({
  chatSessionService: {
    getChatHistory: (...args: unknown[]) => mockGetChatHistory(...args),
  },
}));

const historyResponse = () => ({
  session: { id: buildSessionId("session-1") },
  messages: [],
  export_info: { format_version: "2.0", exported_at: "2024-01-01T00:00:00.000Z" },
  workflow_execution_history: { entries: [], next_cursor: null },
});

const renderHistoryQuery = () => {
  renderHook(() => useChatHistory(buildSessionId("session-1")));
  return mockUseApiQuery.mock.calls[0][0];
};

describe("pending trigger merge characterization (episode item red pin)", () => {
  beforeEach(() => {
    mockGetChatHistory.mockReset();
    mockUseApiQuery.mockReset();
  });

  it("settles a stop subscriber when a later mutation-completion trigger owns the episode reason", async () => {
    mockGetChatHistory.mockImplementation(async (_sessionId, options) => {
      options?.onPersistedActionOutcome?.({ status: "noop", notify: false });
      return historyResponse();
    });
    mockUseApiQuery.mockImplementation((config) => config);
    const queryClient = new QueryClient();
    const stopOutcome = vi.fn();

    const config = renderHistoryQuery();

    await triggerChatHistoryReconciliation(queryClient, buildSessionId("session-1"), "stop-complete", {
      onPersistedActionOutcome: stopOutcome,
    });
    await triggerChatHistoryReconciliation(queryClient, buildSessionId("session-1"), "mutation-completion");
    await config.queryFn();

    expect(mockGetChatHistory).toHaveBeenCalledWith(buildSessionId("session-1"), {
      reconciliationTriggerReason: "mutation-completion",
      onPersistedActionOutcome: expect.any(Function),
    });
    expect(stopOutcome).toHaveBeenCalledOnce();
  });

  it("settles all merged stop subscribers exactly once in registration order", async () => {
    mockGetChatHistory.mockImplementation(async (_sessionId, options) => {
      options?.onPersistedActionOutcome?.({ status: "noop", notify: false });
      options?.onPersistedActionOutcome?.({ status: "noop", notify: false });
      return historyResponse();
    });
    mockUseApiQuery.mockImplementation((config) => config);
    const queryClient = new QueryClient();
    const firstOutcome = vi.fn();
    const secondOutcome = vi.fn();

    const config = renderHistoryQuery();

    await triggerChatHistoryReconciliation(queryClient, buildSessionId("session-1"), "stop-complete", {
      onPersistedActionOutcome: firstOutcome,
    });
    await triggerChatHistoryReconciliation(queryClient, buildSessionId("session-1"), "stop-complete", {
      onPersistedActionOutcome: secondOutcome,
    });
    await config.queryFn();

    expect(mockGetChatHistory).toHaveBeenCalledWith(buildSessionId("session-1"), {
      reconciliationTriggerReason: "stop-complete",
      onPersistedActionOutcome: expect.any(Function),
    });
    expect(firstOutcome).toHaveBeenCalledOnce();
    expect(secondOutcome).toHaveBeenCalledOnce();
  });
});
