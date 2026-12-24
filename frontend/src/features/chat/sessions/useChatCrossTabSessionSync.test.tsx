import { QueryClient } from "@tanstack/react-query";
import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { CACHE_KEYS } from "@/constants/cache";
import { ROUTES } from "@/constants/routes.gen";
import type {
  ChatSessionChangedMutation,
  CrossTabEventEnvelope,
  CrossTabEventFor,
  CrossTabEventType,
} from "@/services/crossTabEvents";
import { renderDiscardableHook } from "@/test/utils/discarded-render";
import { buildSessionId } from "@/test/utils/semantic-type-builders";
import { parseCrossTabEventId, parseCrossTabSourceId } from "@/types/semantic-types.gen";
import {
  closeSessionMutationGate,
  resetChatSaveCoordinatorForTest,
  waitForSessionMutationGateCloseEffects,
} from "./chatSaveCoordinator";
import { createSessionDepartureCommand, type SessionDepartureCommand } from "./sessionDeparture";
import { useChatCrossTabSessionSync } from "./useChatCrossTabSessionSync";

type Handler<TType extends CrossTabEventType> = (event: CrossTabEventEnvelope<CrossTabEventFor<TType>>) => void;

const handlers = vi.hoisted(() => new Map<CrossTabEventType, Set<Handler<CrossTabEventType>>>());
const subscribeMock = vi.hoisted(() =>
  vi.fn((type: CrossTabEventType, handler: Handler<CrossTabEventType>) => {
    const bucket = handlers.get(type) ?? new Set<Handler<CrossTabEventType>>();
    bucket.add(handler);
    handlers.set(type, bucket);
    return () => {
      bucket.delete(handler);
    };
  }),
);

vi.mock("@/services/crossTabEventBus", () => ({
  crossTabEventService: {
    subscribe: subscribeMock,
  },
}));

const publishChanged = (sessionId: string, mutation: ChatSessionChangedMutation = "saved") => {
  for (const handler of handlers.get("chat.session.changed") ?? []) {
    handler({
      crossTabEventId: parseCrossTabEventId("event-1"),
      sourceTabId: parseCrossTabSourceId("tab-a"),
      type: "chat.session.changed",
      createdAt: 1,
      payload: { sessionId: buildSessionId(sessionId), mutation },
    });
  }
};

const publishDeleted = (sessionId: string) => {
  for (const handler of handlers.get("chat.session.deleted") ?? []) {
    handler({
      crossTabEventId: parseCrossTabEventId("event-2"),
      sourceTabId: parseCrossTabSourceId("tab-a"),
      type: "chat.session.deleted",
      createdAt: 1,
      payload: { sessionId: buildSessionId(sessionId) },
    });
  }
};

const createParams = (overrides: Partial<Parameters<typeof useChatCrossTabSessionSync>[0]> = {}) => {
  const queryClient = (() => {
    const queryClient = new QueryClient();
    vi.spyOn(queryClient, "invalidateQueries");
    vi.spyOn(queryClient, "removeQueries");
    return queryClient;
  })();
  const currentSessionId = overrides.currentSessionId ?? buildSessionId("session-1");
  const navigate = overrides.navigate ?? vi.fn();
  const setCurrentSessionId = overrides.setCurrentSessionId ?? vi.fn();
  const clearChat = overrides.clearChat ?? vi.fn();
  const departureCommand: SessionDepartureCommand =
    overrides.departureCommand ??
    createSessionDepartureCommand({
      queryClient,
      getActiveSessionId: () => currentSessionId,
      clearChat,
      setCurrentSessionId,
      navigate,
    });

  return {
    queryClient,
    currentSessionId,
    isStreaming: false,
    navigate,
    setCurrentSessionId,
    clearChat,
    ...overrides,
    departureCommand,
  };
};

describe("useChatCrossTabSessionSync", () => {
  beforeEach(() => {
    handlers.clear();
    subscribeMock.mockClear();
    resetChatSaveCoordinatorForTest();
  });

  afterEach(() => {
    vi.clearAllMocks();
    resetChatSaveCoordinatorForTest();
  });

  it("invalidates session list, session meta, and current history for changed events", () => {
    const params = createParams();
    renderHook(() => useChatCrossTabSessionSync(params));

    act(() => publishChanged("session-1"));

    expect(params.queryClient.invalidateQueries).toHaveBeenCalledWith({ queryKey: CACHE_KEYS.CHAT_SESSIONS });
    expect(params.queryClient.invalidateQueries).toHaveBeenCalledWith({
      queryKey: CACHE_KEYS.CHAT_SESSION_META(buildSessionId("session-1")),
    });
    expect(params.queryClient.invalidateQueries).toHaveBeenCalledWith(
      {
        queryKey: CACHE_KEYS.CHAT_HISTORY(buildSessionId("session-1")),
      },
      { cancelRefetch: false },
    );
    expect(params.queryClient.invalidateQueries).toHaveBeenCalledWith(
      {
        queryKey: CACHE_KEYS.WORKFLOW_EXECUTION_HISTORY_BASE(buildSessionId("session-1")),
      },
      { cancelRefetch: false },
    );
  });

  it("does not cancel an in-flight history refetch when duplicate changed events arrive", () => {
    const params = createParams();
    renderHook(() => useChatCrossTabSessionSync(params));

    act(() => {
      publishChanged("session-1");
      publishChanged("session-1");
    });

    expect(params.queryClient.invalidateQueries).toHaveBeenCalledWith(
      { queryKey: CACHE_KEYS.CHAT_HISTORY(buildSessionId("session-1")) },
      { cancelRefetch: false },
    );
  });

  it("invalidates session list, session meta, and history recovery queries for title-updated (revision unknowning needs a settled runtime history accepted apply to reopen the gate)", () => {
    const params = createParams();
    renderHook(() => useChatCrossTabSessionSync(params));

    act(() => publishChanged("session-1", "title-updated"));

    expect(params.queryClient.invalidateQueries).toHaveBeenCalledWith({ queryKey: CACHE_KEYS.CHAT_SESSIONS });
    expect(params.queryClient.invalidateQueries).toHaveBeenCalledWith({
      queryKey: CACHE_KEYS.CHAT_SESSION_META(buildSessionId("session-1")),
    });
    expect(params.queryClient.invalidateQueries).toHaveBeenCalledWith(
      {
        queryKey: CACHE_KEYS.CHAT_HISTORY(buildSessionId("session-1")),
      },
      { cancelRefetch: false },
    );
    expect(params.queryClient.invalidateQueries).toHaveBeenCalledWith(
      {
        queryKey: CACHE_KEYS.WORKFLOW_EXECUTION_HISTORY_BASE(buildSessionId("session-1")),
      },
      { cancelRefetch: false },
    );
  });

  it("records a title-updated session as title-only (not a graph-changing latest-leaf hint)", () => {
    const params = createParams();
    const { result } = renderHook(() => useChatCrossTabSessionSync(params));

    act(() => publishChanged("session-1", "title-updated"));

    expect(result.current.current.get(buildSessionId("session-1"))).toBe("title-updated");
  });

  it("defers current session history recovery for title-updated while streaming, same as a graph-changing mutation", () => {
    const params = createParams({ isStreaming: true });
    const { rerender } = renderHook((nextParams) => useChatCrossTabSessionSync(nextParams), { initialProps: params });

    act(() => publishChanged("session-1", "title-updated"));
    act(() => publishChanged("session-1", "saved"));

    expect(params.queryClient.invalidateQueries).not.toHaveBeenCalledWith(
      {
        queryKey: CACHE_KEYS.CHAT_HISTORY(buildSessionId("session-1")),
      },
      { cancelRefetch: false },
    );

    rerender({ ...params, isStreaming: false });

    expect(params.queryClient.invalidateQueries).toHaveBeenCalledWith(
      {
        queryKey: CACHE_KEYS.CHAT_HISTORY(buildSessionId("session-1")),
      },
      { cancelRefetch: false },
    );
  });

  it("records the changed session id so history apply can prefer the latest leaf", () => {
    const params = createParams();
    const { result } = renderHook(() => useChatCrossTabSessionSync(params));

    expect(result.current.current.has(buildSessionId("session-1"))).toBe(false);

    act(() => publishChanged("session-1"));

    expect(result.current.current.has(buildSessionId("session-1"))).toBe(true);
  });

  it("clears a leftover changed-session hint when the tab switches away from that session", () => {
    const params = createParams();
    const { result, rerender } = renderHook((props) => useChatCrossTabSessionSync(props), {
      initialProps: params,
    });

    // The hint never got consumed by session-1's own history sync (e.g. its refetch never
    // resolved with different data before the tab navigated away).
    act(() => publishChanged("session-1"));
    expect(result.current.current.has(buildSessionId("session-1"))).toBe(true);

    rerender({ ...params, currentSessionId: buildSessionId("session-2") });

    expect(result.current.current.has(buildSessionId("session-1"))).toBe(false);
  });

  it("does not record an unrelated session id as changed", () => {
    const params = createParams();
    const { result } = renderHook(() => useChatCrossTabSessionSync(params));

    act(() => publishChanged("session-2"));

    expect(result.current.current.has(buildSessionId("session-2"))).toBe(false);
  });

  it("closes the mutation gate and starts recovery for other sessions too, but only records a latest-leaf hint for the current session", async () => {
    const params = createParams();
    const { result } = renderHook(() => useChatCrossTabSessionSync(params));

    // The gate-closed listener defers its recovery invalidation behind
    // waitForPersistedMutationIdle contract, so it lands a microtask after the
    // synchronous cross-tab event handling below.
    await act(async () => publishChanged("session-2"));

    expect(params.queryClient.invalidateQueries).toHaveBeenCalledWith({ queryKey: CACHE_KEYS.CHAT_SESSIONS });
    expect(params.queryClient.invalidateQueries).not.toHaveBeenCalledWith({
      queryKey: CACHE_KEYS.CHAT_HISTORY(buildSessionId("session-1")),
    });
    // The revision gate close is session-scoped, not visible-tab-scoped: an untracked session's
    // stale revision must not be usable once this tab reopens it, so its history recovery is
    // started too (revision freshness contract). Only the visible-session latest-leaf hint is scoped to the
    // current session.
    expect(params.queryClient.invalidateQueries).toHaveBeenCalledWith(
      {
        queryKey: CACHE_KEYS.CHAT_HISTORY(buildSessionId("session-2")),
      },
      { cancelRefetch: false },
    );
    expect(result.current.current.has(buildSessionId("session-2"))).toBe(false);
  });

  it("defers current session history invalidation while streaming and drains after streaming stops", () => {
    const params = createParams({ isStreaming: true });
    const { rerender } = renderHook((nextParams) => useChatCrossTabSessionSync(nextParams), { initialProps: params });

    act(() => publishChanged("session-1"));

    expect(params.queryClient.invalidateQueries).toHaveBeenCalledWith({ queryKey: CACHE_KEYS.CHAT_SESSIONS });
    expect(params.queryClient.invalidateQueries).not.toHaveBeenCalledWith(
      {
        queryKey: CACHE_KEYS.CHAT_HISTORY(buildSessionId("session-1")),
      },
      { cancelRefetch: false },
    );

    rerender({ ...params, isStreaming: false });

    expect(params.queryClient.invalidateQueries).toHaveBeenCalledWith(
      {
        queryKey: CACHE_KEYS.CHAT_HISTORY(buildSessionId("session-1")),
      },
      { cancelRefetch: false },
    );
  });

  it("resolves a gate-closed waiter after streaming stops and performs one recovery", async () => {
    const params = createParams({ isStreaming: true });
    const { rerender } = renderHook((nextParams) => useChatCrossTabSessionSync(nextParams), { initialProps: params });
    const id = buildSessionId("session-1");

    act(() => closeSessionMutationGate(id));
    await act(async () => {
      await Promise.resolve();
    });

    expect(params.queryClient.invalidateQueries).not.toHaveBeenCalledWith(
      { queryKey: CACHE_KEYS.CHAT_HISTORY(id) },
      { cancelRefetch: false },
    );

    rerender({ ...params, isStreaming: false });
    await act(async () => {
      await waitForSessionMutationGateCloseEffects(id);
    });

    expect(params.queryClient.invalidateQueries).toHaveBeenCalledTimes(2);
    expect(params.queryClient.invalidateQueries).toHaveBeenCalledWith(
      { queryKey: CACHE_KEYS.CHAT_HISTORY(id) },
      { cancelRefetch: false },
    );
    expect(params.queryClient.invalidateQueries).toHaveBeenCalledWith(
      { queryKey: CACHE_KEYS.WORKFLOW_EXECUTION_HISTORY_BASE(id) },
      { cancelRefetch: false },
    );
  });

  it("resolves a gate-closed waiter during unmount without starting late recovery", async () => {
    const params = createParams({ isStreaming: true });
    const { unmount } = renderHook(() => useChatCrossTabSessionSync(params));
    const id = buildSessionId("session-1");

    act(() => closeSessionMutationGate(id));
    const closeEffects = waitForSessionMutationGateCloseEffects(id);
    await act(async () => {
      await Promise.resolve();
    });

    unmount();
    await act(async () => {
      await closeEffects;
    });

    expect(params.queryClient.invalidateQueries).not.toHaveBeenCalledWith(
      { queryKey: CACHE_KEYS.CHAT_HISTORY(id) },
      { cancelRefetch: false },
    );
  });

  it("navigates away from a deleted current session when idle", () => {
    const params = createParams();
    renderHook(() => useChatCrossTabSessionSync(params));

    act(() => publishDeleted("session-1"));

    expect(params.queryClient.removeQueries).toHaveBeenCalledWith({
      queryKey: CACHE_KEYS.CHAT_HISTORY(buildSessionId("session-1")),
    });
    expect(params.clearChat).toHaveBeenCalled();
    expect(params.setCurrentSessionId).toHaveBeenCalledWith(undefined);
    expect(params.navigate).toHaveBeenCalledWith(ROUTES.CHAT);
  });

  it("removes deleted non-current session cache without clearing active tab-local state", () => {
    const params = createParams();
    renderHook(() => useChatCrossTabSessionSync(params));

    act(() => publishDeleted("session-2"));

    expect(params.queryClient.removeQueries).toHaveBeenCalledWith({
      queryKey: CACHE_KEYS.CHAT_HISTORY(buildSessionId("session-2")),
    });
    expect(params.queryClient.removeQueries).toHaveBeenCalledWith({
      queryKey: CACHE_KEYS.WORKFLOW_EXECUTION_HISTORY_BASE(buildSessionId("session-2")),
    });
    expect(params.queryClient.removeQueries).toHaveBeenCalledWith({
      queryKey: CACHE_KEYS.CHAT_SESSION_META(buildSessionId("session-2")),
    });
    expect(params.clearChat).not.toHaveBeenCalled();
    expect(params.setCurrentSessionId).not.toHaveBeenCalled();
    expect(params.navigate).not.toHaveBeenCalled();
  });

  it("defers deleted current session navigation while streaming", () => {
    const params = createParams({ isStreaming: true });
    const { rerender } = renderHook((nextParams) => useChatCrossTabSessionSync(nextParams), { initialProps: params });

    act(() => publishDeleted("session-1"));

    expect(params.navigate).not.toHaveBeenCalled();

    rerender({ ...params, isStreaming: false });

    expect(params.navigate).toHaveBeenCalledWith(ROUTES.CHAT);
  });

  it("unsubscribes handlers on unmount", () => {
    const params = createParams();
    const { unmount } = renderHook(() => useChatCrossTabSessionSync(params));

    unmount();
    act(() => publishChanged("session-1"));

    expect(params.queryClient.invalidateQueries).not.toHaveBeenCalled();
  });

  it("drops the departed session's change hints only when the session switch commits", async () => {
    const params = createParams();
    const hook = renderDiscardableHook(useChatCrossTabSessionSync, params);
    hook.result.current.current.set(params.currentSessionId, "saved");

    await hook.startSuspendedTransition({ ...params, currentSessionId: buildSessionId("session-2") });
    await hook.interruptWithUrgentUpdate();
    expect(hook.result.current.current.size).toBe(1);
    await hook.finishTransition();

    expect(hook.result.current.current.size).toBe(0);
  });
});
