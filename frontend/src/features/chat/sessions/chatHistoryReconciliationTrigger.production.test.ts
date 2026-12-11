import { QueryClient } from "@tanstack/react-query";
import { renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { apiResponse } from "@/test/utils/api-response";
import { buildSessionId, buildSettlementGeneration, buildUserId } from "@/test/utils/semantic-type-builders";
import type { RuntimeHistorySettledResponse } from "@/types/api/types.gen";
import { parseSessionRevision } from "@/types/semantic-types.gen";
import type { ChatHistoryResponse } from "./chatHistoryQueryTypes";
import { removeChatHistoryCache, triggerChatHistoryReconciliation } from "./chatHistoryReconciliationTrigger";
import { registerRuntimeHistoryApplyOwner, resetRuntimeHistoryApplyOwnerForTests } from "./runtimeHistoryApplyOwner";
import {
  cancelReconciliation,
  type ReconciliationTriggerReason,
  resetRuntimeReconciliationFacadeForTests,
} from "./runtimeReconciliationFacade";
import { acceptingApply } from "./runtimeReconciliationFacade.test-helpers";
import { useChatHistory } from "./useChatHistory";

type QueryConfig = {
  queryFn: () => Promise<ChatHistoryResponse | undefined>;
};

const mocks = vi.hoisted(() => ({
  getRuntimeHistory: vi.fn(),
  getMetadata: vi.fn(),
  listWorkflowHistory: vi.fn(),
  exportSession: vi.fn(),
  useApiQuery: vi.fn(),
}));

vi.mock("@/hooks/api/useApiQuery", () => ({
  useApiQuery: (config: unknown) => mocks.useApiQuery(config),
}));

vi.mock("@/types/api/sdk.gen", () => ({
  exportChatSessionApiSessionsSessionIdExportGet: mocks.exportSession,
  getChatSessionMetadataApiSessionsSessionIdMetadataGet: mocks.getMetadata,
  getRuntimeHistoryApiSessionsSessionIdRuntimeHistoryGet: mocks.getRuntimeHistory,
  listWorkflowExecutionLogsApiWorkflowsExecutionsGet: mocks.listWorkflowHistory,
}));

const sessionId = buildSessionId("00000000-0000-4000-8000-00000000e201");

const isQueryConfig = (value: unknown): value is QueryConfig =>
  Boolean(value && typeof value === "object" && "queryFn" in value && typeof value.queryFn === "function");

const settledPayload = (revision: number): RuntimeHistorySettledResponse => ({
  status: "settled",
  session_id: sessionId,
  revision: parseSessionRevision(revision),
  settlement_generation: buildSettlementGeneration(revision),
  selection: { kind: "empty" },
  messages: [],
  workflow_history: [],
  action_settlement: null,
});

const setupRuntime = (revision = 7): void => {
  mocks.getRuntimeHistory.mockResolvedValue(apiResponse(settledPayload(revision)));
  mocks.getMetadata.mockResolvedValue(
    apiResponse({
      id: sessionId,
      user_id: buildUserId("00000000-0000-4000-8000-00000000e202"),
      title: "Production fixture",
      created_at: "2026-01-01T00:00:00Z",
      last_activity: "2026-01-01T00:00:00Z",
      revision: parseSessionRevision(revision),
    }),
  );
  mocks.listWorkflowHistory.mockResolvedValue(apiResponse({ entries: [], next_cursor: null }));
};

const renderHistoryQuery = (): QueryConfig => {
  renderHook(() => useChatHistory(sessionId));
  const config: unknown = mocks.useApiQuery.mock.calls[0]?.[0];
  if (!isQueryConfig(config)) {
    throw new Error("useChatHistory did not register a query config");
  }
  return config;
};

const triggerAndQuery = async (
  queryClient: QueryClient,
  config: QueryConfig,
  reason: ReconciliationTriggerReason,
  callback?: (outcome: { status: string; error?: unknown }) => void,
): Promise<ChatHistoryResponse | undefined> => {
  await triggerChatHistoryReconciliation(queryClient, sessionId, reason, {
    onPersistedActionOutcome: callback,
  });
  return config.queryFn();
};

beforeEach(() => {
  mocks.getRuntimeHistory.mockReset();
  mocks.getMetadata.mockReset();
  mocks.listWorkflowHistory.mockReset();
  mocks.exportSession.mockReset();
  mocks.useApiQuery.mockReset();
  mocks.useApiQuery.mockImplementation((config: unknown) => config);
  resetRuntimeReconciliationFacadeForTests();
  resetRuntimeHistoryApplyOwnerForTests();
  // This file exercises episode coalescing/settlement dedup, not the visible-apply commit itself
  // (covered by useChatPageEffects.remotePresentation.test.ts); a stub owner that always accepts
  // keeps that concern out of scope here without reintroducing an unconditional-ack default.
  registerRuntimeHistoryApplyOwner(sessionId, acceptingApply);
});

afterEach(() => {
  resetRuntimeReconciliationFacadeForTests();
  resetRuntimeHistoryApplyOwnerForTests();
  removeChatHistoryCache(new QueryClient(), sessionId);
  vi.restoreAllMocks();
});

describe("production reconciliation episode settlement", () => {
  it("settles a successful subscriber exactly once through useChatHistory and runtime settlement", async () => {
    setupRuntime();
    const callback = vi.fn();
    const result = await triggerAndQuery(new QueryClient(), renderHistoryQuery(), "stop-complete", callback);

    expect(result).toMatchObject({ runtime_reconciliation_reason: "stop-complete" });
    expect(callback).toHaveBeenCalledOnce();
    expect(callback).toHaveBeenCalledWith({ status: "noop", notify: false });
  });

  it("settles an episode added during an in-flight production refetch exactly once", async () => {
    setupRuntime();
    let resolveFirstRuntime: (value: ReturnType<typeof apiResponse>) => void = () => undefined;
    mocks.getRuntimeHistory.mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          resolveFirstRuntime = resolve;
        }),
    );
    const queryClient = new QueryClient();
    const firstCallback = vi.fn();
    const secondCallback = vi.fn();
    const config = renderHistoryQuery();

    // Independent event sequence: A claims the first refetch, B is registered while A is pending,
    // and the first refetch is the only fetch allowed to settle both episodes.
    await triggerChatHistoryReconciliation(queryClient, sessionId, "visible", {
      onPersistedActionOutcome: firstCallback,
    });
    const firstQuery = config.queryFn();
    await Promise.resolve();
    await triggerChatHistoryReconciliation(queryClient, sessionId, "stop-complete", {
      onPersistedActionOutcome: secondCallback,
    });

    resolveFirstRuntime(apiResponse(settledPayload(7)));
    await firstQuery;

    expect(firstCallback).toHaveBeenCalledOnce();
    expect(secondCallback).toHaveBeenCalledOnce();
    expect(secondCallback).toHaveBeenCalledWith({ status: "noop", notify: false });

    await config.queryFn();
    expect(firstCallback).toHaveBeenCalledOnce();
    expect(secondCallback).toHaveBeenCalledOnce();
  });

  const reasonMergeRows = [
    { row: "merge.stop-only", initial: "stop-complete", latest: "stop-complete" },
    { row: "merge.mutation-completion-latest", initial: "stop-complete", latest: "mutation-completion" },
    { row: "merge.visible-latest", initial: "stop-complete", latest: "visible" },
    { row: "merge.event-latest", initial: "stop-complete", latest: "event" },
    { row: "merge.route-latest", initial: "stop-complete", latest: "route" },
    { row: "merge.stop-latest-with-subscriber", initial: "visible", latest: "stop-complete" },
  ] satisfies ReadonlyArray<{ row: string; initial: ReconciliationTriggerReason; latest: ReconciliationTriggerReason }>;

  it.each(reasonMergeRows)("consumes $row through one production episode", async ({ initial, latest }) => {
    setupRuntime();
    const queryClient = new QueryClient();
    const callback = vi.fn();
    const config = renderHistoryQuery();

    await triggerChatHistoryReconciliation(queryClient, sessionId, initial, {
      onPersistedActionOutcome: callback,
    });
    await triggerChatHistoryReconciliation(queryClient, sessionId, latest);
    const result = await config.queryFn();
    if (!result) throw new Error("production history query did not return data");

    expect(result.runtime_reconciliation_reason).toBe(latest);
    expect(callback).toHaveBeenCalledOnce();
  });

  it("settles typed terminal handoff exactly once", async () => {
    mocks.getRuntimeHistory.mockRejectedValue({ status: 404 });
    setupRuntime();
    mocks.getRuntimeHistory.mockRejectedValue({ status: 404 });
    const callback = vi.fn();

    await expect(triggerAndQuery(new QueryClient(), renderHistoryQuery(), "route", callback)).rejects.toThrow(
      "Runtime history reconciliation handed off: session-gone",
    );
    expect(callback).toHaveBeenCalledOnce();
    expect(callback).toHaveBeenCalledWith({ status: "failed", error: { status: 404 } });
  });

  it("settles owner cancellation exactly once and drops the claimed episode", async () => {
    let resolveRuntime: (value: ReturnType<typeof apiResponse>) => void = () => undefined;
    mocks.getRuntimeHistory.mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveRuntime = resolve;
        }),
    );
    setupRuntime();
    mocks.getRuntimeHistory.mockImplementation(
      () =>
        new Promise((resolve) => {
          resolveRuntime = resolve;
        }),
    );
    const callback = vi.fn();
    const queryClient = new QueryClient();
    const config = renderHistoryQuery();
    await triggerChatHistoryReconciliation(queryClient, sessionId, "visible", {
      onPersistedActionOutcome: callback,
    });
    const query = config.queryFn();
    await Promise.resolve();
    cancelReconciliation(sessionId);
    resolveRuntime(apiResponse(settledPayload(7)));

    await expect(query).rejects.toThrow("Failed to fetch chat history");
    expect(callback).toHaveBeenCalledOnce();
    expect(callback).toHaveBeenCalledWith({ status: "aborted" });
  });

  it("settles a metadata query failure exactly once", async () => {
    setupRuntime();
    const error = new Error("metadata failure");
    mocks.getMetadata.mockRejectedValue(error);
    const callback = vi.fn();

    await expect(triggerAndQuery(new QueryClient(), renderHistoryQuery(), "event", callback)).rejects.toThrow(error);
    expect(callback).toHaveBeenCalledOnce();
    expect(callback).toHaveBeenCalledWith({ status: "failed", error });
  });

  it("isolates a throwing production subscriber from later subscribers", async () => {
    setupRuntime();
    const report = vi.spyOn(console, "error").mockImplementation(() => undefined);
    const throwing = vi.fn(() => {
      throw new Error("subscriber failed");
    });
    const later = vi.fn();
    const queryClient = new QueryClient();
    const config = renderHistoryQuery();

    await triggerChatHistoryReconciliation(queryClient, sessionId, "stop-complete", {
      onPersistedActionOutcome: throwing,
    });
    await triggerChatHistoryReconciliation(queryClient, sessionId, "stop-complete", {
      onPersistedActionOutcome: later,
    });
    await config.queryFn();

    expect(throwing).toHaveBeenCalledOnce();
    expect(later).toHaveBeenCalledOnce();
    expect(report).toHaveBeenCalledWith("Chat reconciliation callback failed", expect.any(Error));
  });

  it("defers production callback re-entry to the next episode", async () => {
    setupRuntime(7);
    mocks.getRuntimeHistory
      .mockResolvedValueOnce(apiResponse(settledPayload(7)))
      .mockResolvedValueOnce(apiResponse(settledPayload(8)));
    const queryClient = new QueryClient();
    const calls: string[] = [];
    const next = vi.fn(() => calls.push("next"));
    const first = vi.fn(() => {
      calls.push("first");
      void triggerChatHistoryReconciliation(queryClient, sessionId, "visible", {
        onPersistedActionOutcome: next,
      });
    });
    const config = renderHistoryQuery();

    await triggerChatHistoryReconciliation(queryClient, sessionId, "stop-complete", {
      onPersistedActionOutcome: first,
    });
    await config.queryFn();
    await new Promise((resolve) => setTimeout(resolve, 0));
    await config.queryFn();

    expect(calls).toEqual(["first", "next"]);
    expect(first).toHaveBeenCalledOnce();
    expect(next).toHaveBeenCalledOnce();
  });
});
