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
import { SERVER_ERROR_CODE } from "@/types/api/contracts.gen";
import type { SessionId, SettlementGeneration } from "@/types/semantic-types.gen";
import {
  closeSessionMutationGate,
  commitAcceptedApplyRevision,
  getExpectedSessionRevision,
  isSessionMutationGateClosed,
  registerSessionMutationGateClosedListener,
  resetChatSaveCoordinatorForTest,
  runPersistedSessionMutation,
  SessionMutationGateClosedError,
  seedSessionRevisionForTest,
} from "../sessions/chatSaveCoordinator";
import { chatSessionService } from "../sessions/chatSessionService";
import { createLocalStreamLifecycle } from "../sessions/localStreamLifecycle";
import {
  isPersistedMutationGateClosed as isRuntimeMutationGateClosed,
  resetRuntimeUpgradeOwnerForTests,
} from "../sessions/runtimeReconciliationUpgradeOwner";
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

describe("visible history recovery scheduler", () => {
  let visibilityState: DocumentVisibilityState;
  let queryClient: QueryClient;
  let settlementGenerationRef: { current: SettlementGeneration | null };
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
    settlementGenerationRef = { current: buildSettlementGeneration(11) };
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

  const renderScheduler = (
    overrides: Partial<{
      sessionId: SessionId;
      currentSessionId: SessionId;
      isTempMode: boolean;
      isStreaming?: boolean;
    }> = {},
  ) =>
    renderHook(
      (props) =>
        useVisibleHistoryRecoveryEffect({
          ...props,
          queryClient,
          localStreamLifecycle,
          lastAppliedSettlementGenerationRef: settlementGenerationRef,
        }),
      {
        initialProps: {
          sessionId,
          currentSessionId: sessionId,
          isTempMode: false,
          isStreaming: false,
          ...overrides,
        },
      },
    );

  const advance = async (milliseconds: number) => {
    await act(async () => {
      vi.advanceTimersByTime(milliseconds);
      await Promise.resolve();
      await Promise.resolve();
    });
  };

  it.each([
    { random: 0, deadline: 10_000 },
    { random: 0.999_999, deadline: 12_000 },
  ])("dispatches at the literal base plus non-negative jitter deadline", async ({ random, deadline }) => {
    vi.mocked(Math.random).mockReturnValue(random);
    renderScheduler();

    await advance(deadline - 1);
    expect(probe).not.toHaveBeenCalled();
    await advance(1);
    expect(probe).toHaveBeenCalledOnce();
  });
  it.each([
    { name: "temporary", overrides: { isTempMode: true } },
    { name: "missing route", overrides: { sessionId: undefined } },
    { name: "inactive route", overrides: { currentSessionId: buildSessionId("session-2") } },
  ])("does not probe a $name session", async ({ overrides }) => {
    renderScheduler(overrides);
    await advance(30_000);
    expect(probe).not.toHaveBeenCalled();
  });
  it("aborts the transport at three seconds and ignores a late result", async () => {
    const request = createDeferred<ReturnType<typeof matchingProbe>>();
    let signal: AbortSignal | undefined;
    probe.mockImplementation((_sessionId: SessionId, nextSignal?: AbortSignal) => {
      signal = nextSignal;
      return request.promise;
    });
    const gateListener = vi.fn();
    const unregister = registerSessionMutationGateClosedListener(gateListener);
    renderScheduler();

    await advance(10_000);
    expect(signal?.aborted).toBe(false);
    await advance(2_999);
    expect(signal?.aborted).toBe(false);
    await advance(1);
    expect(signal?.aborted).toBe(true);

    request.resolve({
      ...matchingProbe(),
      revision: buildSessionRevision(8),
    });
    await advance(0);
    expect(gateListener).not.toHaveBeenCalled();
    unregister();
  });
  it("coalesces missed deadlines into one probe after gate-triggered reconciliation settles", async () => {
    const recovery = createDeferred<void>();
    const gateListener = vi.fn(() => recovery.promise);
    const unregister = registerSessionMutationGateClosedListener(gateListener);
    probe.mockResolvedValueOnce({ ...matchingProbe(), revision: buildSessionRevision(8) });
    renderScheduler();

    await advance(10_000);
    expect(probe).toHaveBeenCalledOnce();
    expect(gateListener).toHaveBeenCalledOnce();
    expect(isSessionMutationGateClosed(sessionId)).toBe(true);

    await advance(25_000);
    expect(probe).toHaveBeenCalledOnce();
    await act(async () => {
      recovery.resolve();
      await recovery.promise;
      await Promise.resolve();
      await Promise.resolve();
    });
    await advance(0);
    expect(probe).toHaveBeenCalledTimes(2);
    unregister();
  });
  it("restarts canonical recovery when a probe finds a mismatch while the mutation gate is already closed", async () => {
    closeSessionMutationGate(sessionId);
    const gateListener = vi.fn();
    const unregister = registerSessionMutationGateClosedListener(gateListener);
    renderScheduler();

    await advance(10_000);

    expect(probe).toHaveBeenCalledOnce();
    expect(gateListener).toHaveBeenCalledOnce();
    expect(gateListener).toHaveBeenCalledWith(sessionId, undefined);
    expect(isSessionMutationGateClosed(sessionId)).toBe(true);
    unregister();
  });

  // Missed-event acceptance: a focus recovery that discovers a newer canonical snapshot via the
  // periodic probe (not a cross-tab event, which could be lost) must reject a persisted mutation
  // attempted while the gate is closed, and only an explicit/immediate accepted apply
  // (commitAcceptedApplyRevision) may reopen it; a plain response commit must never reopen it.
  it("rejects a persisted mutation after missed-event focus recovery closes the gate, and reopens only after an accepted apply", async () => {
    probe.mockResolvedValueOnce({ ...matchingProbe(), revision: buildSessionRevision(8) });
    renderScheduler();

    await advance(10_000);
    expect(probe).toHaveBeenCalledOnce();
    expect(isSessionMutationGateClosed(sessionId)).toBe(true);

    const rejectedMutation = runPersistedSessionMutation(sessionId, async (revision) => revision);
    await expect(rejectedMutation).rejects.toThrow(SessionMutationGateClosedError);
    expect(isSessionMutationGateClosed(sessionId)).toBe(true);

    // Only the settled runtime history's accepted apply (never a plain response commit) may reopen
    // the gate; simulate that terminal transition completing.
    commitAcceptedApplyRevision(sessionId, buildSessionRevision(8));
    expect(isSessionMutationGateClosed(sessionId)).toBe(false);

    const acceptedMutation = await runPersistedSessionMutation(sessionId, async (revision) => revision);
    expect(acceptedMutation).toEqual(buildSessionRevision(8));
  });
  it("keeps periodic probes single-flight until an immediate visible recovery finishes", async () => {
    const recovery = createDeferred<void>();
    vi.mocked(queryClient.refetchQueries).mockReturnValue(recovery.promise);
    renderScheduler();

    act(() => window.dispatchEvent(new Event("focus")));
    await advance(16);
    expect(queryClient.refetchQueries).toHaveBeenCalledOnce();
    await advance(30_000);
    expect(probe).not.toHaveBeenCalled();

    recovery.resolve();
    await advance(0);
    await advance(9_999);
    expect(probe).not.toHaveBeenCalled();
    await advance(1);
    expect(probe).toHaveBeenCalledOnce();
  });
  it("keeps hidden sessions at zero probes and coalesces return work into full recovery", async () => {
    visibilityState = "hidden";
    renderScheduler();
    await advance(30_000);
    expect(probe).not.toHaveBeenCalled();

    visibilityState = "visible";
    act(() => document.dispatchEvent(new Event("visibilitychange")));
    await advance(16);
    expect(queryClient.refetchQueries).toHaveBeenCalledOnce();
    expect(probe).not.toHaveBeenCalled();
  });
  it("aborts a hidden probe and makes its late mismatch a non-effect", async () => {
    const request = createDeferred<ReturnType<typeof matchingProbe>>();
    let signal: AbortSignal | undefined;
    probe.mockImplementation((_sessionId: SessionId, nextSignal?: AbortSignal) => {
      signal = nextSignal;
      return request.promise;
    });
    const gateListener = vi.fn();
    const unregister = registerSessionMutationGateClosedListener(gateListener);
    renderScheduler();
    await advance(10_000);

    visibilityState = "hidden";
    act(() => document.dispatchEvent(new Event("visibilitychange")));
    expect(signal?.aborted).toBe(true);
    request.resolve({ ...matchingProbe(), revision: buildSessionRevision(8) });
    await advance(0);
    expect(gateListener).not.toHaveBeenCalled();
    expect(isSessionMutationGateClosed(sessionId)).toBe(false);
    unregister();
  });

  it("aborts an in-flight probe on session change", async () => {
    const request = createDeferred<ReturnType<typeof matchingProbe>>();
    let signal: AbortSignal | undefined;
    probe.mockImplementation((_sessionId: SessionId, nextSignal?: AbortSignal) => {
      signal = nextSignal;
      return request.promise;
    });
    const rendered = renderScheduler();
    await advance(10_000);

    const nextSessionId = buildSessionId("session-2");
    rendered.rerender({
      sessionId: nextSessionId,
      currentSessionId: nextSessionId,
      isTempMode: false,
      isStreaming: false,
    });
    expect(signal?.aborted).toBe(true);
  });
  it("aborts an in-flight probe on unmount", async () => {
    const request = createDeferred<ReturnType<typeof matchingProbe>>();
    let signal: AbortSignal | undefined;
    probe.mockImplementation((_sessionId: SessionId, nextSignal?: AbortSignal) => {
      signal = nextSignal;
      return request.promise;
    });
    const rendered = renderScheduler();
    await advance(10_000);

    rendered.unmount();
    expect(signal?.aborted).toBe(true);
  });

  it("aborts an in-flight probe when authentication becomes required", async () => {
    const request = createDeferred<ReturnType<typeof matchingProbe>>();
    let signal: AbortSignal | undefined;
    probe.mockImplementation((_sessionId: SessionId, nextSignal?: AbortSignal) => {
      signal = nextSignal;
      return request.promise;
    });
    renderScheduler();
    await advance(10_000);

    act(() => authRecoveryService.requireAuth(new Error("expired")));
    expect(signal?.aborted).toBe(true);
  });

  it("stops a scheduled probe when the auth session generation changes without a marker transition", async () => {
    renderScheduler();
    expect(authRecoveryService.getAuthRequiredSnapshot()).toBeNull();

    act(() => authRecoveryService.advanceGeneration());
    expect(authRecoveryService.getAuthRequiredSnapshot()).toBeNull();
    await advance(30_000);

    expect(probe).not.toHaveBeenCalled();
  });

  it("aborts an in-flight probe and rejects its late mismatch after an auth generation-only change", async () => {
    const request = createDeferred<ReturnType<typeof matchingProbe>>();
    let signal: AbortSignal | undefined;
    probe.mockImplementation((_sessionId: SessionId, nextSignal?: AbortSignal) => {
      signal = nextSignal;
      return request.promise;
    });
    renderScheduler();
    await advance(10_000);

    act(() => authRecoveryService.advanceGeneration());
    expect(signal?.aborted).toBe(true);

    request.resolve({ ...matchingProbe(), revision: buildSessionRevision(8) });
    await advance(0);
    expect(isSessionMutationGateClosed(sessionId)).toBe(false);
    expect(getExpectedSessionRevision(sessionId)).toBe(buildSessionRevision(7));
    expect(queryClient.invalidateQueries).not.toHaveBeenCalled();
    expect(queryClient.refetchQueries).not.toHaveBeenCalled();
    expect(queryClient.setQueryData).not.toHaveBeenCalled();
  });

  it("cancels immediate recovery and remains paused after an auth generation-only change", async () => {
    const recovery = createDeferred<void>();
    vi.mocked(queryClient.refetchQueries).mockReturnValue(recovery.promise);
    const cancelQueries = vi.spyOn(queryClient, "cancelQueries");
    renderScheduler();

    act(() => window.dispatchEvent(new Event("focus")));
    await advance(16);
    expect(queryClient.refetchQueries).toHaveBeenCalledOnce();

    act(() => authRecoveryService.advanceGeneration());
    expect(cancelQueries).toHaveBeenCalledWith({ queryKey: ["chat", "history", sessionId] });

    recovery.resolve();
    await advance(0);
    await advance(30_000);
    expect(probe).not.toHaveBeenCalled();
  });

  it("resumes through full recovery only after the auth-required marker clears", async () => {
    renderScheduler();

    act(() => authRecoveryService.requireAuth(new Error("expired")));
    await advance(30_000);
    expect(probe).not.toHaveBeenCalled();
    expect(queryClient.refetchQueries).not.toHaveBeenCalled();

    act(() => authRecoveryService.clearAuthRequired());
    await advance(16);
    expect(queryClient.refetchQueries).toHaveBeenCalledOnce();
  });

  it("hands a probe authentication failure to the existing auth owner", async () => {
    const authError = { status: 401 };
    authRecoveryService.setRecoveryEnabled(false);
    probe.mockRejectedValue(authError);
    renderScheduler();

    await advance(10_000);
    expect(authRecoveryService.getAuthRequiredSnapshot()).toEqual({ error: authError });
    expect(isSessionMutationGateClosed(sessionId)).toBe(false);
  });
  it("hands a probe runtime-version mismatch to the existing upgrade owner", async () => {
    probe.mockRejectedValue({
      status: 409,
      error_id: "11111111-1111-4111-8111-111111111111",
      error_code: SERVER_ERROR_CODE.RUNTIME_CONTRACT_VERSION_MISMATCH,
      category: "server",
      detail: "upgrade required",
      workflow_error_policy: null,
    });
    renderScheduler();

    await advance(10_000);
    expect(isRuntimeMutationGateClosed()).toBe(true);
    expect(isSessionMutationGateClosed(sessionId)).toBe(false);
  });
  it("hands a session-not-found probe failure to the departure owner without canonical side effects", async () => {
    probe.mockRejectedValue({ status: 404 });
    renderScheduler();

    await advance(10_000);

    expect(mockDepartureCommand).toHaveBeenCalledOnce();
    expect(mockDepartureCommand).toHaveBeenCalledWith(sessionId, "session-gone");
    expect(isSessionMutationGateClosed(sessionId)).toBe(false);
    expect(getExpectedSessionRevision(sessionId)).toBe(buildSessionRevision(7));
    expect(queryClient.invalidateQueries).not.toHaveBeenCalled();
    expect(queryClient.refetchQueries).not.toHaveBeenCalled();
    expect(queryClient.setQueryData).not.toHaveBeenCalled();
  });
  it("finishes a transient probe failure without closing the mutation gate", async () => {
    probe.mockRejectedValue(new Error("temporary network failure"));
    renderScheduler();

    await advance(10_000);

    expect(mockDepartureCommand).not.toHaveBeenCalled();
    expect(isSessionMutationGateClosed(sessionId)).toBe(false);
    expect(getExpectedSessionRevision(sessionId)).toBe(buildSessionRevision(7));
    expect(queryClient.invalidateQueries).not.toHaveBeenCalled();
    expect(queryClient.refetchQueries).not.toHaveBeenCalled();
    expect(queryClient.setQueryData).not.toHaveBeenCalled();
  });

  it("finishes an invalid probe contract without treating it as a mismatch", async () => {
    probe.mockResolvedValue({ status: "settled", revision: buildSessionRevision(7) });
    renderScheduler();

    await advance(10_000);

    expect(mockDepartureCommand).not.toHaveBeenCalled();
    expect(isSessionMutationGateClosed(sessionId)).toBe(false);
    expect(getExpectedSessionRevision(sessionId)).toBe(buildSessionRevision(7));
    expect(queryClient.invalidateQueries).not.toHaveBeenCalled();
    expect(queryClient.refetchQueries).not.toHaveBeenCalled();
    expect(queryClient.setQueryData).not.toHaveBeenCalled();
  });

  it.each([
    {
      name: "matching result",
      result: matchingProbe(),
      expectedClosed: false,
    },
    {
      name: "unsettled result",
      result: {
        status: "unsettled" as const,
        retry_deadline_utc: new Date(Date.now() + 1_000).toISOString(),
        minimum_retry_after_ms: buildDurationMilliseconds(250),
      },
      expectedClosed: true,
    },
  ])("applies the literal non-effect/reconciliation rule for a $name", async ({ result, expectedClosed }) => {
    probe.mockResolvedValue(result);
    renderScheduler();
    await advance(10_000);
    expect(isSessionMutationGateClosed(sessionId)).toBe(expectedClosed);
    expect(queryClient.setQueryData).not.toHaveBeenCalled();
  });
});
