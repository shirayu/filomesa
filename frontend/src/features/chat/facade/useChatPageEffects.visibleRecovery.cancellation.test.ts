import type { QueryClient } from "@tanstack/react-query";
import { act, cleanup, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { authRecoveryService } from "@/hooks/auth/authRecoveryService";
import { buildSessionId, buildSessionRevision, buildSettlementGeneration } from "@/test/utils/semantic-type-builders";
import {
  getExpectedSessionRevision,
  isSessionMutationGateClosed,
  registerSessionMutationGateClosedListener,
  resetChatSaveCoordinatorForTest,
  seedSessionRevisionForTest,
} from "../sessions/chatSaveCoordinator";
import { chatSessionService } from "../sessions/chatSessionService";
import { createLocalStreamLifecycle } from "../sessions/localStreamLifecycle";
import { resetRuntimeUpgradeOwnerForTests } from "../sessions/runtimeReconciliationUpgradeOwner";
import { createTestQueryClient } from "./useChatPageEffects.testUtils";
import { useVisibleHistoryRecoveryEffect } from "./useChatPageEffects.visibleRecovery";

const mockDepartureCommand = vi.hoisted(() => vi.fn());

vi.mock("@/features/chat/sessions/sessionDepartureManager", () => ({
  useOptionalSessionDepartureManager: () => ({ command: mockDepartureCommand }),
}));

const sessionId = buildSessionId("session-1");

interface Deferred<T> {
  promise: Promise<T>;
  resolve: (value: T) => void;
  reject: (reason?: unknown) => void;
}

const createDeferred = <T>(): Deferred<T> => {
  let resolve: (value: T) => void = () => undefined;
  let reject: (reason?: unknown) => void = () => undefined;
  const promise = new Promise<T>((nextResolve, nextReject) => {
    resolve = nextResolve;
    reject = nextReject;
  });
  return { promise, resolve, reject };
};

const matchingProbe = () => ({
  status: "settled" as const,
  revision: buildSessionRevision(7),
  settlement_generation: buildSettlementGeneration(11),
});

describe("visible history recovery cancellation", () => {
  let visibilityState: DocumentVisibilityState;
  let queryClient: QueryClient;
  let probe: ReturnType<typeof vi.spyOn>;
  let localStreamLifecycle: ReturnType<typeof createLocalStreamLifecycle>;

  beforeEach(() => {
    vi.useFakeTimers();
    vi.spyOn(Math, "random").mockReturnValue(0);
    visibilityState = "visible";
    vi.spyOn(document, "visibilityState", "get").mockImplementation(() => visibilityState);
    vi.stubGlobal("requestAnimationFrame", (callback: FrameRequestCallback) =>
      window.setTimeout(() => callback(performance.now()), 16),
    );
    vi.stubGlobal("cancelAnimationFrame", (handle: number) => window.clearTimeout(handle));
    authRecoveryService.resetForTesting();
    mockDepartureCommand.mockReset();
    resetChatSaveCoordinatorForTest();
    resetRuntimeUpgradeOwnerForTests();
    seedSessionRevisionForTest(sessionId, 7);
    queryClient = createTestQueryClient();
    localStreamLifecycle = createLocalStreamLifecycle();
    probe = vi.spyOn(chatSessionService, "probeRuntimeHistory").mockResolvedValue(matchingProbe());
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

  const renderScheduler = () =>
    renderHook(() =>
      useVisibleHistoryRecoveryEffect({
        sessionId,
        currentSessionId: sessionId,
        isTempMode: false,
        isStreaming: false,
        queryClient,
        localStreamLifecycle,
        lastAppliedSettlementGenerationRef: { current: buildSettlementGeneration(11) },
      }),
    );

  const advance = async (milliseconds: number) => {
    await act(async () => {
      vi.advanceTimersByTime(milliseconds);
      await Promise.resolve();
      await Promise.resolve();
    });
  };

  it("cancels a pending recovery frame before hidden state can start it", async () => {
    renderScheduler();

    act(() => window.dispatchEvent(new Event("focus")));
    visibilityState = "hidden";
    act(() => document.dispatchEvent(new Event("visibilitychange")));

    await advance(16);

    expect(queryClient.refetchQueries).not.toHaveBeenCalled();
    expect(probe).not.toHaveBeenCalled();
  });

  it("continues scheduling after a visible recovery rejection", async () => {
    const firstRecovery = createDeferred<void>();
    const secondRecovery = createDeferred<void>();
    vi.mocked(queryClient.refetchQueries)
      .mockReturnValueOnce(firstRecovery.promise)
      .mockReturnValueOnce(secondRecovery.promise);
    renderScheduler();

    act(() => window.dispatchEvent(new Event("focus")));
    await advance(16);
    expect(queryClient.refetchQueries).toHaveBeenCalledOnce();

    await act(async () => {
      firstRecovery.reject(new Error("recovery failed"));
      await Promise.resolve();
      await Promise.resolve();
    });

    act(() => window.dispatchEvent(new Event("focus")));
    await advance(16);
    expect(queryClient.refetchQueries).toHaveBeenCalledTimes(2);
    secondRecovery.resolve();
  });

  it("ignores a late recovery rejection after the pending work is cancelled", async () => {
    const recovery = createDeferred<void>();
    vi.mocked(queryClient.refetchQueries).mockReturnValue(recovery.promise);
    vi.spyOn(queryClient, "cancelQueries");
    const gateListener = vi.fn();
    const unregister = registerSessionMutationGateClosedListener(gateListener);
    renderScheduler();

    act(() => window.dispatchEvent(new Event("focus")));
    await advance(16);
    expect(queryClient.refetchQueries).toHaveBeenCalledOnce();

    visibilityState = "hidden";
    act(() => document.dispatchEvent(new Event("visibilitychange")));
    expect(queryClient.cancelQueries).toHaveBeenCalledWith({ queryKey: ["chat", "history", sessionId] });

    await act(async () => {
      recovery.reject(new Error("late recovery failure"));
      await Promise.resolve();
      await Promise.resolve();
    });
    await advance(30_000);

    expect(queryClient.refetchQueries).toHaveBeenCalledOnce();
    expect(probe).not.toHaveBeenCalled();
    expect(gateListener).not.toHaveBeenCalled();
    expect(isSessionMutationGateClosed(sessionId)).toBe(false);
    expect(getExpectedSessionRevision(sessionId)).toBe(buildSessionRevision(7));
    unregister();
  });
});
