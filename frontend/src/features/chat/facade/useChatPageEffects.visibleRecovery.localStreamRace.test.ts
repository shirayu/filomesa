import type { QueryClient } from "@tanstack/react-query";
import { act, cleanup, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { authRecoveryService } from "@/hooks/auth/authRecoveryService";
import {
  buildDurationMilliseconds,
  buildSessionId,
  buildSessionRevision,
  buildSettlementGeneration,
} from "@/test/utils/semantic-type-builders";
import { consumePendingReconciliationTrigger } from "../sessions/chatHistoryReconciliationTrigger";
import {
  commitAcceptedApplyRevision,
  isSessionMutationGateClosed,
  resetChatSaveCoordinatorForTest,
} from "../sessions/chatSaveCoordinator";
import { chatSessionService } from "../sessions/chatSessionService";
import { createLocalStreamLifecycle } from "../sessions/localStreamLifecycle";
import { resetRuntimeUpgradeOwnerForTests } from "../sessions/runtimeReconciliationUpgradeOwner";
import { createTestQueryClient } from "./useChatPageEffects.testUtils";
import { useVisibleHistoryRecoveryEffect } from "./useChatPageEffects.visibleRecovery";

const sessionId = buildSessionId("session-1");

interface Deferred<T> {
  promise: Promise<T>;
  resolve: (value: T) => void;
}

const createDeferred = <T>(): Deferred<T> => {
  let resolve: (value: T) => void = () => undefined;
  const promise = new Promise<T>((nextResolve) => {
    resolve = nextResolve;
  });
  return { promise, resolve };
};

const unsettledProbe = () => ({
  status: "unsettled" as const,
  retry_deadline_utc: new Date(Date.now() + 1_000).toISOString(),
  minimum_retry_after_ms: buildDurationMilliseconds(250),
});

describe("visible recovery and local stream race", () => {
  let queryClient: QueryClient;
  let localStreamLifecycle: ReturnType<typeof createLocalStreamLifecycle>;
  let probe: ReturnType<typeof vi.spyOn>;

  beforeEach(() => {
    vi.useFakeTimers();
    vi.spyOn(Math, "random").mockReturnValue(0);
    vi.spyOn(document, "visibilityState", "get").mockReturnValue("visible");
    vi.stubGlobal("requestAnimationFrame", (callback: FrameRequestCallback) =>
      window.setTimeout(() => callback(performance.now()), 16),
    );
    vi.stubGlobal("cancelAnimationFrame", (handle: number) => window.clearTimeout(handle));
    authRecoveryService.resetForTesting();
    resetChatSaveCoordinatorForTest();
    resetRuntimeUpgradeOwnerForTests();
    queryClient = createTestQueryClient();
    localStreamLifecycle = createLocalStreamLifecycle();
    probe = vi.spyOn(chatSessionService, "probeRuntimeHistory");
  });

  afterEach(() => {
    cleanup();
    vi.clearAllTimers();
    vi.useRealTimers();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
    authRecoveryService.resetForTesting();
    resetChatSaveCoordinatorForTest();
    resetRuntimeUpgradeOwnerForTests();
  });

  const advance = async (milliseconds: number) => {
    await act(async () => {
      vi.advanceTimersByTime(milliseconds);
      await Promise.resolve();
      await Promise.resolve();
    });
  };

  const renderScheduler = (isStreaming = false) =>
    renderHook(
      ({ streaming }) =>
        useVisibleHistoryRecoveryEffect({
          sessionId,
          currentSessionId: sessionId,
          isTempMode: false,
          queryClient,
          localStreamLifecycle,
          isStreaming: streaming,
          lastAppliedSettlementGenerationRef: { current: buildSettlementGeneration(11) },
        }),
      { initialProps: { streaming: isStreaming } },
    );

  it("defers an unsettled response until an already-active stream terminates", async () => {
    "same-tab-visible-probe-local-stream-gate-race";
    const probeResponse = createDeferred<ReturnType<typeof unsettledProbe>>();
    probe.mockReturnValue(probeResponse.promise);
    const stream = localStreamLifecycle.begin(sessionId);
    renderScheduler();

    await advance(10_000);
    expect(probe).toHaveBeenCalledOnce();
    expect(isSessionMutationGateClosed(sessionId)).toBe(false);

    stream.end();
    probeResponse.resolve(unsettledProbe());
    await advance(0);

    expect(isSessionMutationGateClosed(sessionId)).toBe(true);
    await advance(16);
    expect(queryClient.refetchQueries).toHaveBeenCalledOnce();
    expect(consumePendingReconciliationTrigger(sessionId).reason).toBe("local-stream");

    commitAcceptedApplyRevision(sessionId, buildSessionRevision(8));
    expect(isSessionMutationGateClosed(sessionId)).toBe(false);
  });

  it("defers an unsettled response that arrives while the probe-captured stream is still active", async () => {
    const probeResponse = createDeferred<ReturnType<typeof unsettledProbe>>();
    probe.mockReturnValue(probeResponse.promise);
    const stream = localStreamLifecycle.begin(sessionId);
    renderScheduler();

    await advance(10_000);
    probeResponse.resolve(unsettledProbe());
    await advance(0);

    expect(isSessionMutationGateClosed(sessionId)).toBe(false);
    expect(queryClient.refetchQueries).not.toHaveBeenCalled();

    stream.end();
    await advance(16);

    expect(isSessionMutationGateClosed(sessionId)).toBe(true);
    expect(queryClient.refetchQueries).toHaveBeenCalledOnce();
  });

  it("waits for a stream that starts after probe capture and coalesces multiple episodes", async () => {
    const probeResponse = createDeferred<ReturnType<typeof unsettledProbe>>();
    probe.mockReturnValue(probeResponse.promise);
    renderScheduler();

    await advance(10_000);
    const first = localStreamLifecycle.begin(sessionId);
    const second = localStreamLifecycle.begin(sessionId);
    probeResponse.resolve(unsettledProbe());
    await advance(0);

    expect(isSessionMutationGateClosed(sessionId)).toBe(false);
    first.end();
    await advance(16);
    expect(queryClient.refetchQueries).not.toHaveBeenCalled();
    expect(isSessionMutationGateClosed(sessionId)).toBe(false);

    second.end();
    await advance(16);
    expect(queryClient.refetchQueries).toHaveBeenCalledOnce();
    expect(isSessionMutationGateClosed(sessionId)).toBe(true);
  });

  it("waits for the React streaming state to become idle before closing the gate", async () => {
    const probeResponse = createDeferred<ReturnType<typeof unsettledProbe>>();
    probe.mockReturnValue(probeResponse.promise);
    const stream = localStreamLifecycle.begin(sessionId);
    const { rerender } = renderScheduler(true);

    await advance(10_000);
    probeResponse.resolve(unsettledProbe());
    await advance(0);

    stream.end();
    await advance(0);
    expect(isSessionMutationGateClosed(sessionId)).toBe(false);
    expect(queryClient.refetchQueries).not.toHaveBeenCalled();

    rerender({ streaming: false });
    await advance(16);

    expect(isSessionMutationGateClosed(sessionId)).toBe(true);
    expect(queryClient.refetchQueries).toHaveBeenCalledOnce();
  });
});
