import { QueryClient } from "@tanstack/react-query";
import { renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { buildSessionId } from "@/test/utils/semantic-type-builders";
import {
  triggerChatHistoryReconciliation,
  triggerVisibleChatHistoryReconciliation,
} from "./chatHistoryReconciliationTrigger";
import { useChatHistory } from "./useChatHistory";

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

describe("useChatHistory", () => {
  it("configures API query when session id is available", async () => {
    const response = {
      session: { id: buildSessionId("session-1") },
      messages: [],
      export_info: { format_version: "2.0", exported_at: "2024-01-01T00:00:00.000Z" },
      workflow_execution_history: { entries: [], next_cursor: null },
    };
    mockGetChatHistory.mockResolvedValue(response);
    mockUseApiQuery.mockImplementation((config) => config);

    renderHook(() => useChatHistory(buildSessionId("session-1")));
    const config = mockUseApiQuery.mock.calls[0][0];

    expect(config.queryKey).toEqual(["chat", "history", buildSessionId("session-1")]);
    expect(config.enabled).toBe(true);
    expect(config.retry).toBe(false);
    await expect(config.queryFn()).resolves.toEqual(response);
    expect(mockGetChatHistory).toHaveBeenCalledWith(buildSessionId("session-1"), {
      reconciliationTriggerReason: "event",
      onPersistedActionOutcome: undefined,
    });
  });

  it("attributes the fetch to a caller-recorded reconciliation reason exactly once", async () => {
    // Regression: Stop complete/explicit search navigation call triggerChatHistoryReconciliation with a
    // specific reason before forcing a refetch. That reason must reach the facade on the next queryFn
    // run and must not leak into any run after it.
    const response = {
      session: { id: buildSessionId("session-1") },
      messages: [],
      export_info: { format_version: "2.0", exported_at: "2024-01-01T00:00:00.000Z" },
      workflow_execution_history: { entries: [], next_cursor: null },
    };
    mockGetChatHistory.mockResolvedValue(response);
    mockUseApiQuery.mockImplementation((config) => config);
    const queryClient = new QueryClient();

    renderHook(() => useChatHistory(buildSessionId("session-1")));
    const config = mockUseApiQuery.mock.calls[0][0];

    await triggerChatHistoryReconciliation(queryClient, buildSessionId("session-1"), "stop-complete");
    await config.queryFn();
    await config.queryFn();

    expect(mockGetChatHistory).toHaveBeenNthCalledWith(1, buildSessionId("session-1"), {
      reconciliationTriggerReason: "stop-complete",
      onPersistedActionOutcome: undefined,
    });
    expect(mockGetChatHistory).toHaveBeenNthCalledWith(2, buildSessionId("session-1"), {
      reconciliationTriggerReason: "event",
      onPersistedActionOutcome: undefined,
    });
  });

  it("forwards the dedicated visible recovery reason exactly once", async () => {
    const response = {
      session: { id: buildSessionId("session-1") },
      messages: [],
      export_info: { format_version: "2.0", exported_at: "2024-01-01T00:00:00.000Z" },
      workflow_execution_history: { entries: [], next_cursor: null },
    };
    mockGetChatHistory.mockResolvedValue(response);
    mockUseApiQuery.mockImplementation((config) => config);
    const queryClient = new QueryClient();

    renderHook(() => useChatHistory(buildSessionId("session-1")));
    const config = mockUseApiQuery.mock.calls[0][0];

    await triggerVisibleChatHistoryReconciliation(queryClient, buildSessionId("session-1"));
    await config.queryFn();
    await config.queryFn();

    expect(mockGetChatHistory).toHaveBeenNthCalledWith(1, buildSessionId("session-1"), {
      reconciliationTriggerReason: "visible",
      onPersistedActionOutcome: undefined,
    });
    expect(mockGetChatHistory).toHaveBeenNthCalledWith(2, buildSessionId("session-1"), {
      reconciliationTriggerReason: "event",
      onPersistedActionOutcome: undefined,
    });
  });

  it("carries a mutation-completion caller reason to exactly one history fetch", async () => {
    const response = {
      session: { id: buildSessionId("session-1") },
      messages: [],
      export_info: { format_version: "2.0", exported_at: "2024-01-01T00:00:00.000Z" },
      workflow_execution_history: { entries: [], next_cursor: null },
    };
    mockGetChatHistory.mockResolvedValue(response);
    mockUseApiQuery.mockImplementation((config) => config);
    const queryClient = new QueryClient();

    renderHook(() => useChatHistory(buildSessionId("session-1")));
    const config = mockUseApiQuery.mock.calls[0][0];

    await triggerChatHistoryReconciliation(queryClient, buildSessionId("session-1"), "mutation-completion");
    await config.queryFn();
    await config.queryFn();

    expect(mockGetChatHistory).toHaveBeenNthCalledWith(1, buildSessionId("session-1"), {
      reconciliationTriggerReason: "mutation-completion",
      onPersistedActionOutcome: undefined,
    });
    expect(mockGetChatHistory).toHaveBeenNthCalledWith(2, buildSessionId("session-1"), {
      reconciliationTriggerReason: "event",
      onPersistedActionOutcome: undefined,
    });
  });

  it("passes a stop-complete save-status callback to exactly one history fetch", async () => {
    const response = {
      session: { id: buildSessionId("session-1") },
      messages: [],
      export_info: { format_version: "2.0", exported_at: "2024-01-01T00:00:00.000Z" },
      workflow_execution_history: { entries: [], next_cursor: null },
    };
    mockGetChatHistory.mockResolvedValue(response);
    mockUseApiQuery.mockImplementation((config) => config);
    const queryClient = new QueryClient();
    const onPersistedActionOutcome = vi.fn();

    renderHook(() => useChatHistory(buildSessionId("session-1")));
    const config = mockUseApiQuery.mock.calls[0][0];

    await triggerChatHistoryReconciliation(queryClient, buildSessionId("session-1"), "stop-complete", {
      onPersistedActionOutcome,
    });
    await config.queryFn();
    await config.queryFn();

    expect(mockGetChatHistory).toHaveBeenNthCalledWith(1, buildSessionId("session-1"), {
      reconciliationTriggerReason: "stop-complete",
      onPersistedActionOutcome: expect.any(Function),
    });
    expect(mockGetChatHistory).toHaveBeenNthCalledWith(2, buildSessionId("session-1"), {
      reconciliationTriggerReason: "event",
      onPersistedActionOutcome: undefined,
    });
  });

  it("disables query and throws when session id is missing", async () => {
    mockUseApiQuery.mockImplementation((config) => config);
    renderHook(() => useChatHistory(null));
    const config = mockUseApiQuery.mock.calls[0][0];

    expect(config.queryKey).toEqual(["chat", "history", "none"]);
    expect(config.enabled).toBe(false);
    await expect(config.queryFn()).rejects.toThrow("Session ID is required");
  });
});
