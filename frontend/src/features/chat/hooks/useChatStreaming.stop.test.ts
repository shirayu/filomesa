import { QueryClient } from "@tanstack/react-query";
import { describe, expect, it, vi } from "vitest";
import { CACHE_KEYS } from "@/constants/cache";
import { ROUTES } from "@/constants/routes.gen";
import { consumePendingReconciliationTrigger } from "@/features/chat/sessions/chatHistoryReconciliationTrigger";
import { getExpectedSessionRevision, seedSessionRevisionForTest } from "@/features/chat/sessions/chatSaveCoordinator";
import { createSessionDepartureCommand } from "@/features/chat/sessions/sessionDeparture";
import { buildActionId, buildMessageId, buildSessionId } from "@/test/utils/semantic-type-builders";
import { trustedSessionRevision } from "@/types/semantic-types.gen";
import { isStopBusy, runStopMessage, type StopTarget } from "./useChatStreaming.stop";

describe("isStopBusy", () => {
  it("is busy while stopping", () => {
    expect(isStopBusy("stopping")).toBe(true);
  });

  it("stays busy after a failed stop so the user can retry via Stop", () => {
    expect(isStopBusy("stop-failed")).toBe(true);
  });

  it("is not busy when idle or stopped", () => {
    expect(isStopBusy("idle")).toBe(false);
    expect(isStopBusy("stopped")).toBe(false);
  });
});

describe("runStopMessage", () => {
  const makeDeps = (
    overrides: Partial<Parameters<typeof runStopMessage>[0]> = {},
  ): Parameters<typeof runStopMessage>[0] => {
    let pinnedStopTarget: StopTarget | null = overrides.pinnedStopTarget ?? null;
    const defaults: Parameters<typeof runStopMessage>[0] = {
      currentSessionId: buildSessionId("session-1"),
      streamingMessageId: buildMessageId("assistant-1"),
      streamingActionId: buildActionId("action-1"),
      pinnedStopTarget,
      getPinnedStopTarget: vi.fn(() => pinnedStopTarget),
      setStopState: vi.fn(),
      setPinnedStopTarget: vi.fn((target: StopTarget | null) => {
        pinnedStopTarget = target;
      }),
      stopStream: vi.fn(),
      abortLocalStream: vi.fn(),
      onSessionGone: vi.fn(),
      onStopError: vi.fn(),
      onStopPersistedActionOutcome: vi.fn(),
      queryClient: new QueryClient(),
    };
    return { ...defaults, ...overrides };
  };

  it("aborts the local stream directly when there is no persisted session/streaming message", async () => {
    const deps = makeDeps({ currentSessionId: undefined, streamingMessageId: null });

    await runStopMessage(deps);

    expect(deps.stopStream).not.toHaveBeenCalled();
    expect(deps.setStopState).not.toHaveBeenCalled();
    expect(deps.abortLocalStream).toHaveBeenCalledTimes(1);
  });

  it("awaits the stop API before aborting the local stream on success", async () => {
    const callOrder: string[] = [];
    const deps = makeDeps({
      setStopState: vi.fn((state: string) => callOrder.push(`state:${state}`)),
      stopStream: vi.fn(async () => {
        callOrder.push("stopStream:start");
        await Promise.resolve();
        callOrder.push("stopStream:resolved");
      }),
      abortLocalStream: vi.fn(() => callOrder.push("abortLocalStream")),
    });

    await runStopMessage(deps);

    expect(deps.stopStream).toHaveBeenCalledWith(
      buildSessionId("session-1"),
      buildMessageId("assistant-1"),
      buildActionId("action-1"),
    );
    expect(callOrder).toEqual([
      "state:stopping",
      "stopStream:start",
      "stopStream:resolved",
      "state:stopped",
      "abortLocalStream",
    ]);
    expect(deps.setPinnedStopTarget).toHaveBeenLastCalledWith(null);
  });

  it("triggers a facade reconciliation refetch for the stopped session after a successful stop", async () => {
    const queryClient = new QueryClient();
    const refetchQueries = vi.spyOn(queryClient, "refetchQueries").mockResolvedValue();
    const deps = makeDeps({
      queryClient,
    });

    await runStopMessage(deps);
    await Promise.resolve();

    expect(refetchQueries).toHaveBeenCalledWith({ queryKey: ["chat", "history", buildSessionId("session-1")] });
  });

  it("commits complete stop settlement revision and emits saved proof for partial assistant", async () => {
    const deps = makeDeps({
      stopStream: vi.fn().mockResolvedValue({
        status: "terminal-complete",
        action_id: buildActionId("action-1"),
        action_kind: "send",
        session_id: buildSessionId("session-1"),
        revision: trustedSessionRevision(3),
        settlement_generation: 1,
        selection_kind: "selected_leaf",
        selected_message_id: buildMessageId("assistant-1"),
        terminal_result: { status: "persisted", partial: true },
      }),
    });

    await runStopMessage(deps);

    expect(deps.onStopPersistedActionOutcome).toHaveBeenCalledWith(
      expect.objectContaining({
        status: "saved",
        actionKind: "stop-partial-assistant",
      }),
    );
  });

  it("does not abort the local stream when stop returns pending without saved proof", async () => {
    const deps = makeDeps({
      stopStream: vi.fn().mockResolvedValue({
        status: "stop-pending",
        action_id: buildActionId("action-1"),
        retry_deadline_utc: new Date(Date.now() + 1000).toISOString(),
        minimum_retry_after_ms: 1000,
      }),
    });

    await runStopMessage(deps);

    expect(deps.abortLocalStream).not.toHaveBeenCalled();
    expect(deps.setStopState).toHaveBeenLastCalledWith("stop-failed");
    expect(deps.onStopPersistedActionOutcome).not.toHaveBeenCalled();

    const episode = consumePendingReconciliationTrigger(buildSessionId("session-1"));
    episode.onPersistedActionOutcome?.({ status: "failed" });
    expect(deps.onStopPersistedActionOutcome).toHaveBeenCalledOnce();
    expect(deps.onStopPersistedActionOutcome).toHaveBeenCalledWith({ status: "failed" });
  });

  it("departs through the session-gone command when the deleted-session stop status is returned", async () => {
    const onSessionGone = vi.fn();
    const deps = makeDeps({
      stopStream: vi.fn().mockResolvedValue({ status: "terminal-session-deleted" }),
      onSessionGone,
    });

    await runStopMessage(deps);

    expect(onSessionGone).toHaveBeenCalledWith(buildSessionId("session-1"));
    expect(deps.onStopPersistedActionOutcome).toHaveBeenCalledWith({ status: "failed" });
    expect(deps.abortLocalStream).not.toHaveBeenCalled();
    expect(deps.setStopState).not.toHaveBeenCalledWith("stopped");
  });

  it("clears deleted session state and navigates away from the deleted session", async () => {
    const sessionId = buildSessionId("session-1");
    const clearChat = vi.fn();
    const setCurrentSessionId = vi.fn();
    const navigate = vi.fn();
    const queryClient = new QueryClient();
    const removeQueries = vi.spyOn(queryClient, "removeQueries");
    vi.spyOn(queryClient, "refetchQueries").mockResolvedValue(undefined);
    const depart = createSessionDepartureCommand({
      queryClient,
      getActiveSessionId: () => sessionId,
      clearChat,
      setCurrentSessionId,
      navigate,
    });
    seedSessionRevisionForTest(sessionId, 3);
    const deps = makeDeps({
      currentSessionId: sessionId,
      queryClient,
      stopStream: vi.fn().mockResolvedValue({ status: "terminal-session-deleted" }),
      onSessionGone: (goneSessionId) => depart(goneSessionId, "session-gone"),
    });

    await runStopMessage(deps);

    expect(removeQueries).toHaveBeenNthCalledWith(1, { queryKey: CACHE_KEYS.CHAT_HISTORY(sessionId) });
    expect(removeQueries).toHaveBeenNthCalledWith(2, {
      queryKey: CACHE_KEYS.WORKFLOW_EXECUTION_HISTORY_BASE(sessionId),
    });
    expect(clearChat).toHaveBeenCalledTimes(1);
    expect(setCurrentSessionId).toHaveBeenCalledWith(undefined);
    expect(navigate).toHaveBeenCalledWith(ROUTES.CHAT);
    expect(() => getExpectedSessionRevision(sessionId)).toThrow();
    expect(queryClient.refetchQueries).not.toHaveBeenCalled();
  });

  it("does not abort the local stream when the stop API fails, marks stop-failed, and surfaces the error", async () => {
    const stopError = new Error("stop failed");
    const queryClient = new QueryClient();
    const refetchQueries = vi.spyOn(queryClient, "refetchQueries").mockResolvedValue();
    const deps = makeDeps({
      stopStream: vi.fn().mockRejectedValue(stopError),
      queryClient,
    });

    await runStopMessage(deps);

    expect(deps.setStopState).toHaveBeenNthCalledWith(1, "stopping");
    expect(deps.setStopState).toHaveBeenNthCalledWith(2, "stop-failed");
    expect(deps.abortLocalStream).not.toHaveBeenCalled();
    expect(deps.onStopError).toHaveBeenCalledWith(stopError);
    expect(refetchQueries).not.toHaveBeenCalled();
  });

  it("retries against the pinned target when the live stream has already been cleared", async () => {
    // Regression: after a failed stop, cleanup can clear streamingMessageId to null
    // before the user retries Stop. The retry must still target the stream the user
    // originally tried to stop, not bail out as "nothing to stop".
    const pinnedStopTarget: StopTarget = {
      sessionId: buildSessionId("session-1"),
      assistantMessageId: buildMessageId("assistant-1"),
      actionId: buildActionId("action-1"),
    };
    const deps = makeDeps({
      currentSessionId: buildSessionId("session-1"),
      streamingMessageId: null,
      pinnedStopTarget,
      stopStream: vi.fn().mockResolvedValue(undefined),
    });

    await runStopMessage(deps);

    expect(deps.stopStream).toHaveBeenCalledWith(
      buildSessionId("session-1"),
      buildMessageId("assistant-1"),
      buildActionId("action-1"),
    );
    expect(deps.abortLocalStream).toHaveBeenCalledTimes(1);
  });

  it("pins the target on first attempt so a subsequent retry has something to reuse", async () => {
    const deps = makeDeps({ stopStream: vi.fn().mockRejectedValue(new Error("stop failed")) });

    await runStopMessage(deps);

    expect(deps.setPinnedStopTarget).toHaveBeenCalledWith({
      sessionId: buildSessionId("session-1"),
      assistantMessageId: buildMessageId("assistant-1"),
      actionId: buildActionId("action-1"),
    });
  });

  it("ignores a stale successful stop response after the pinned target changed mid-flight", async () => {
    // Regression: the user switches sessions (or a session-change effect resets the
    // pinned target) while an earlier session's stop request is still in flight. That
    // late response must not resurrect "stopped" state or abort the new session's
    // stream.
    let resolveStopStream: () => void = () => {};
    const otherSessionTarget: StopTarget = {
      sessionId: buildSessionId("session-2"),
      assistantMessageId: buildMessageId("assistant-2"),
      actionId: buildActionId("action-2"),
    };
    const deps = makeDeps({
      stopStream: vi.fn(
        () =>
          new Promise<void>((resolve) => {
            resolveStopStream = resolve;
          }),
      ),
    });

    const runPromise = runStopMessage(deps);
    // Simulate a session switch happening while the stop request is still pending.
    deps.setPinnedStopTarget(otherSessionTarget);
    resolveStopStream();
    await runPromise;

    expect(deps.setStopState).not.toHaveBeenCalledWith("stopped");
    expect(deps.abortLocalStream).not.toHaveBeenCalled();
    // The newer pinned target must survive untouched.
    expect(deps.getPinnedStopTarget()).toEqual(otherSessionTarget);
  });

  it("ignores a stale failed stop response after the pinned target changed mid-flight", async () => {
    let rejectStopStream: (error: unknown) => void = () => {};
    const otherSessionTarget: StopTarget = {
      sessionId: buildSessionId("session-2"),
      assistantMessageId: buildMessageId("assistant-2"),
      actionId: buildActionId("action-2"),
    };
    const deps = makeDeps({
      stopStream: vi.fn(
        () =>
          new Promise<void>((_resolve, reject) => {
            rejectStopStream = reject;
          }),
      ),
    });

    const runPromise = runStopMessage(deps);
    deps.setPinnedStopTarget(otherSessionTarget);
    rejectStopStream(new Error("stop failed"));
    await runPromise;

    expect(deps.setStopState).not.toHaveBeenCalledWith("stop-failed");
    expect(deps.onStopError).not.toHaveBeenCalled();
    expect(deps.getPinnedStopTarget()).toEqual(otherSessionTarget);
  });
});
