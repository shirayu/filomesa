import { afterEach, describe, expect, it, vi } from "vitest";
import { createInvalidPayload } from "@/test/utils/raw-boundary";
import { buildMessageId, buildSessionId } from "@/test/utils/semantic-type-builders";
import { RUNTIME_CONTRACT_VERSION, SERVER_ERROR_CODE } from "@/types/api/contracts.gen";
import type { RuntimeHistorySettledResponse, RuntimeHistoryUnsettled } from "@/types/api/types.gen";
import {
  trustedReconciliationEpisodeGeneration,
  trustedSessionRevision,
  trustedSettlementGeneration,
} from "@/types/semantic-types.gen";
import {
  closeSessionMutationGate,
  commitExactAcceptedApplyRevision,
  getExpectedSessionRevision,
  isSessionMutationGateClosed,
  resetChatSaveCoordinatorForTest,
} from "./chatSaveCoordinator";
import type { RuntimeHistoryApplyContext } from "./runtimeHistoryApplyOwner";
import {
  cancelReconciliation,
  enqueueReconciliationTrigger,
  type ReconciliationAckResult,
  type ReconciliationOutcome,
  resetRuntimeReconciliationFacadeForTests,
} from "./runtimeReconciliationFacade";
import { requestImmediateReconciliationRetry } from "./runtimeReconciliationFacade.episode";
import { runReconciliationTrigger } from "./runtimeReconciliationFacade.request";
import {
  acceptingApply,
  appliedAckFor,
  contractConflictApply,
  rejectingApply,
} from "./runtimeReconciliationFacade.test-helpers";
import { resetRuntimeUpgradeOwnerForTests } from "./runtimeReconciliationUpgradeOwner";

const sessionId = buildSessionId("00000000-0000-4000-8000-000000000001");
const otherSessionId = buildSessionId("00000000-0000-4000-8000-000000000002");

const settledPayload = (generation = 3): RuntimeHistorySettledResponse =>
  createInvalidPayload<RuntimeHistorySettledResponse>({
    status: "settled",
    session_id: sessionId,
    revision: trustedSessionRevision(2),
    settlement_generation: trustedSettlementGeneration(generation),
    selection: { kind: "empty" },
    messages: [],
    workflow_history: [],
  });

const unsettledPayload = (nowMs: number, minimumRetryAfterMs = 5, deadlineOffsetMs = 10): RuntimeHistoryUnsettled =>
  createInvalidPayload<RuntimeHistoryUnsettled>({
    status: "unsettled",
    session_id: sessionId,
    retry_deadline_utc: new Date(nowMs + deadlineOffsetMs).toISOString(),
    minimum_retry_after_ms: minimumRetryAfterMs,
  });

const runtimeVersionMismatchError = () => ({
  detail: "runtime contract version mismatch",
  error_id: "11111111-1111-4111-8111-111111111111",
  error_code: SERVER_ERROR_CODE.RUNTIME_CONTRACT_VERSION_MISMATCH,
  category: "server",
  status: 500,
  workflow_error_policy: null,
});

afterEach(() => {
  resetRuntimeReconciliationFacadeForTests();
  resetRuntimeUpgradeOwnerForTests();
  resetChatSaveCoordinatorForTest();
});

describe("runtime reconciliation facade", () => {
  it("includes validation field paths and reasons in a contract-failure handoff", async () => {
    const outcome = await runReconciliationTrigger(sessionId, "route", {
      apply: acceptingApply,
      fetch: vi.fn().mockResolvedValue({ status: "settled", revision: "invalid" }),
    });

    expect(outcome.kind).toBe("terminal-handoff");
    if (outcome.kind === "terminal-handoff") {
      expect(outcome.handoff).toMatchObject({ kind: "contract-failure" });
      if (outcome.handoff.kind === "contract-failure") {
        expect(outcome.handoff.cause).toContain("'revision':");
        expect(outcome.handoff.cause).toMatch(/revision.*expected/i);
      }
    }
  });

  it("validates, applies, and acknowledges a settled payload exactly once", async () => {
    const apply = vi.fn().mockImplementation(acceptingApply);
    const outcome = await runReconciliationTrigger(sessionId, "route", {
      apply,
      fetch: vi.fn().mockResolvedValue(settledPayload()),
    });

    expect(outcome).toEqual({ kind: "settled", payload: settledPayload() });
    expect(apply).toHaveBeenCalledOnce();
  });

  it("does not commit revision or emit an outcome when the reducer rejects the acknowledgment", async () => {
    const apply = vi.fn().mockImplementation(rejectingApply);
    const onOutcome = vi.fn();
    const outcome = await runReconciliationTrigger(sessionId, "route", {
      apply,
      onOutcome,
      fetch: vi.fn().mockResolvedValue(settledPayload()),
    });

    expect(outcome.kind).toBe("owner-cancelled");
    expect(onOutcome).toHaveBeenCalledTimes(1);
  });

  it.each([
    {
      name: "settled identity selection",
      buildAck: (context: RuntimeHistoryApplyContext): ReconciliationAckResult => ({
        accepted: true,
        disposition: "applied",
        settledIdentity: {
          ...context.settledIdentity,
          selection: {
            kind: "selected-leaf",
            message_id: buildMessageId("ack-selection-mismatch"),
          },
        },
        episodeGeneration: context.episodeGeneration,
      }),
    },
    {
      name: "episode generation",
      buildAck: (context: RuntimeHistoryApplyContext): ReconciliationAckResult => ({
        accepted: true,
        disposition: "applied",
        settledIdentity: context.settledIdentity,
        episodeGeneration: trustedReconciliationEpisodeGeneration(99),
      }),
    },
  ])("rejects a claimed applied acknowledgment with a mismatched $name", async ({ buildAck }) => {
    const apply = vi.fn((_payload: RuntimeHistorySettledResponse, context: RuntimeHistoryApplyContext) =>
      buildAck(context),
    );
    const outcome = await runReconciliationTrigger(sessionId, "route", {
      apply,
      fetch: vi.fn().mockResolvedValue(settledPayload()),
    });

    expect(outcome).toEqual({ kind: "owner-cancelled", reason: "stale-generation" });
    expect(apply).toHaveBeenCalledOnce();
  });

  it("does not retain revision or gate side effects when the applied ack generation is mutated", async () => {
    closeSessionMutationGate(sessionId);
    const apply = vi.fn((_payload: RuntimeHistorySettledResponse, context: RuntimeHistoryApplyContext) => {
      // This models an apply owner that reaches the production exact-acceptance port but returns
      // a claimed ack with one mutated semantic field. The field mutation must be rejected before
      // the port commits the revision or reopens the gate.
      const mutatedAck = {
        ...appliedAckFor(context),
        episodeGeneration: trustedReconciliationEpisodeGeneration(99),
      };
      expect(() => commitExactAcceptedApplyRevision(mutatedAck, context, context.settledIdentity)).toThrow();
      return {
        accepted: false,
        rejectionReason: "stale",
        settledIdentity: context.settledIdentity,
        episodeGeneration: context.episodeGeneration,
      } satisfies ReconciliationAckResult;
    });

    const outcome = await runReconciliationTrigger(sessionId, "route", {
      apply,
      fetch: vi.fn().mockResolvedValue(settledPayload()),
    });

    expect(outcome).toEqual({ kind: "owner-cancelled", reason: "stale-generation" });
    expect(() => getExpectedSessionRevision(sessionId)).toThrow();
    expect(isSessionMutationGateClosed(sessionId)).toBe(true);
  });

  it("rejects a pending acknowledgment whose snapshot identity is not the settled identity", async () => {
    const apply = vi.fn(
      (_payload: RuntimeHistorySettledResponse, context: RuntimeHistoryApplyContext) =>
        ({
          accepted: true,
          disposition: "pending",
          settledIdentity: context.settledIdentity,
          pendingSnapshotIdentity: {
            ...context.settledIdentity,
            selection: { kind: "selected-leaf", message_id: buildMessageId("pending-selection-mismatch") },
          },
          episodeGeneration: context.episodeGeneration,
        }) satisfies ReconciliationAckResult,
    );

    const outcome = await runReconciliationTrigger(sessionId, "route", {
      apply,
      fetch: vi.fn().mockResolvedValue(settledPayload()),
    });

    expect(outcome).toEqual({ kind: "owner-cancelled", reason: "stale-generation" });
  });

  it("terminal-handoffs a same-clock-selection-conflict ack as a contract failure instead of a retryable owner-cancellation", async () => {
    const apply = vi.fn().mockImplementation(contractConflictApply);
    const onOutcome = vi.fn();
    const outcome = await runReconciliationTrigger(sessionId, "route", {
      apply,
      onOutcome,
      fetch: vi.fn().mockResolvedValue(settledPayload()),
    });

    expect(outcome).toEqual({
      kind: "terminal-handoff",
      handoff: { kind: "contract-failure", cause: "same-clock-selection-conflict" },
    });
    expect(apply).toHaveBeenCalledOnce();
    expect(onOutcome).toHaveBeenCalledTimes(1);
  });

  it("retries unsettled responses with monotonic delays derived from receipt time and backend minimum", async () => {
    const nowMs = Date.now();
    const fetch = vi
      .fn()
      .mockResolvedValueOnce(unsettledPayload(nowMs))
      .mockResolvedValueOnce(unsettledPayload(nowMs))
      .mockResolvedValue(settledPayload());
    const sleep = vi.fn().mockResolvedValue(undefined);

    await runReconciliationTrigger(sessionId, "route", {
      apply: acceptingApply,
      fetch,
      sleep,
      now: () => nowMs,
    });

    expect(sleep.mock.calls).toEqual([[10], [10]]);
  });

  it("keeps retry targets unaffected by wall clock jumps between attempts (monotonic, not wall-clock derived)", async () => {
    let wallClock = 1_000_000;
    const now = () => wallClock;
    const nowAtScheduleTime = now();
    const fetch = vi
      .fn()
      .mockResolvedValueOnce(unsettledPayload(nowAtScheduleTime, 5, 50))
      .mockResolvedValue(settledPayload());
    const sleep = vi.fn().mockImplementation(async () => {
      // Simulate the wall clock jumping backwards between attempts; the delay was
      // already computed from receipt-relative deadlines and must not be recomputed.
      wallClock -= 1_000_000;
    });

    await runReconciliationTrigger(sessionId, "route", {
      apply: acceptingApply,
      fetch,
      sleep,
      now,
    });

    expect(sleep).toHaveBeenCalledWith(50);
  });

  it("hands off transient-exhausted once after five transient attempts", async () => {
    const outcome = await runReconciliationTrigger(sessionId, "route", {
      apply: acceptingApply,
      fetch: vi.fn().mockRejectedValue(new TypeError("offline")),
      sleep: vi.fn().mockResolvedValue(undefined),
    });

    expect(outcome).toEqual({
      kind: "terminal-handoff",
      handoff: { kind: "transient-exhausted", attempts: 5 },
    });
  });

  it("deduplicates upgrade-required handoff through the production facade path", async () => {
    const fetch = vi.fn().mockRejectedValue(runtimeVersionMismatchError());
    const options = {
      apply: acceptingApply,
      fetch,
    };

    const first = await runReconciliationTrigger(sessionId, "route", options);
    const second = await runReconciliationTrigger(otherSessionId, "route", options);

    expect(first).toEqual({
      kind: "terminal-handoff",
      handoff: { kind: "upgrade-required", expected_version: RUNTIME_CONTRACT_VERSION },
      cause: runtimeVersionMismatchError(),
    });
    expect(second).toEqual({
      kind: "duplicate-upgrade-required",
      expected_version: RUNTIME_CONTRACT_VERSION,
    });
  });

  it("gives a trigger arriving in flight the latest trailing result", async () => {
    let resolveFirstFetch: (value: unknown) => void = () => undefined;
    const fetch = vi
      .fn()
      .mockImplementationOnce(() => new Promise((resolve) => (resolveFirstFetch = resolve)))
      .mockResolvedValueOnce(settledPayload(4));
    const firstApply = vi.fn().mockImplementation(acceptingApply);
    const trailingApply = vi.fn().mockImplementation(acceptingApply);

    const first = runReconciliationTrigger(sessionId, "route", { apply: firstApply, fetch });
    await vi.waitFor(() => expect(fetch).toHaveBeenCalledOnce());
    const trailing = runReconciliationTrigger(sessionId, "event", { apply: trailingApply, fetch });
    resolveFirstFetch(settledPayload(3));

    await expect(first).resolves.toEqual({ kind: "settled", payload: settledPayload(3) });
    await expect(trailing).resolves.toEqual({ kind: "settled", payload: settledPayload(4) });
    expect(fetch).toHaveBeenCalledTimes(2);
    expect(firstApply).toHaveBeenCalledWith(settledPayload(3), expect.any(Object));
    expect(trailingApply).toHaveBeenCalledWith(settledPayload(4), expect.any(Object));
  });

  it("gives owner cancellation priority over a ready settled result in the same turn", async () => {
    const apply = vi.fn().mockImplementation(acceptingApply);
    const onOutcome = vi.fn();
    const fetch = vi.fn().mockImplementation(async () => {
      cancelReconciliation(sessionId);
      return settledPayload();
    });

    await runReconciliationTrigger(sessionId, "route", { apply, onOutcome, fetch });

    expect(apply).not.toHaveBeenCalled();
    expect(onOutcome).toHaveBeenCalledWith({ kind: "owner-cancelled", reason: "stopped" });
  });

  it("rejects late results from a cancelled episode without touching tree, selection, revision, or gate", async () => {
    const apply = vi.fn().mockImplementation(acceptingApply);
    let resolveFetch: (value: unknown) => void = () => undefined;
    let fetchSignal: AbortSignal | undefined;
    const fetch = vi.fn().mockImplementation((_sessionId: string, signal: AbortSignal) => {
      fetchSignal = signal;
      return new Promise((resolve) => (resolveFetch = resolve));
    });

    const pending = runReconciliationTrigger(sessionId, "route", { apply, fetch });
    cancelReconciliation(sessionId);
    expect(fetchSignal?.aborted).toBe(true);
    resolveFetch(settledPayload());

    const outcome = await pending;
    expect(outcome).toEqual({ kind: "owner-cancelled", reason: "stopped" });
    expect(apply).not.toHaveBeenCalled();
  });

  it("replaces an in-flight trigger with the latest one instead of queueing every trigger", async () => {
    let resolveFirstFetch: (value: unknown) => void = () => undefined;
    const fetch = vi
      .fn()
      .mockImplementationOnce(() => new Promise((resolve) => (resolveFirstFetch = resolve)))
      .mockResolvedValue(settledPayload());
    const outcomes: ReconciliationOutcome[] = [];

    enqueueReconciliationTrigger(sessionId, "route", {
      apply: acceptingApply,
      fetch,
      onOutcome: (outcome) => outcomes.push(outcome),
    });
    enqueueReconciliationTrigger(sessionId, "visible", {
      apply: acceptingApply,
      fetch,
      onOutcome: (outcome) => outcomes.push(outcome),
    });
    enqueueReconciliationTrigger(sessionId, "event", {
      apply: acceptingApply,
      fetch,
      onOutcome: (outcome) => outcomes.push(outcome),
    });

    resolveFirstFetch(settledPayload(1));
    await vi.waitFor(() => expect(outcomes.length).toBeGreaterThan(0));
    await vi.waitFor(() => expect(fetch).toHaveBeenCalledTimes(2));
  });

  it("cancels a pending timer and starts the next attempt immediately without resetting the attempt count", async () => {
    vi.useFakeTimers();
    try {
      const nowMs = Date.now();
      const fetch = vi
        .fn()
        .mockResolvedValueOnce(unsettledPayload(nowMs, 5, 10_000))
        .mockResolvedValue(settledPayload());
      const outcomePromise = runReconciliationTrigger(sessionId, "route", {
        apply: acceptingApply,
        fetch,
        now: () => nowMs,
      });

      // Let the first attempt resolve and its retry timer get armed (real setTimeout
      // registration happens on a microtask after the fetch promise settles), then
      // trigger again before the 10s timer would fire. The wake must reuse the same
      // running episode/attempt count rather than starting a second transport, so
      // exactly one more fetch call happens and the original caller's outcome
      // settles instead of waiting out the full timer.
      await vi.waitFor(() => expect(fetch).toHaveBeenCalledTimes(1), { timeout: 1000 });
      await vi.advanceTimersByTimeAsync(0);
      enqueueReconciliationTrigger(sessionId, "visible", { apply: acceptingApply, fetch });

      const outcome = await outcomePromise;
      expect(outcome.kind).toBe("settled");
      expect(fetch).toHaveBeenCalledTimes(2);
    } finally {
      vi.useRealTimers();
    }
  });

  it("starts the retry immediately when the latest trigger arrives during the transport attempt", async () => {
    vi.useFakeTimers();
    try {
      const nowMs = Date.now();
      let resolveFirstFetch: (value: unknown) => void = () => undefined;
      const fetch = vi
        .fn()
        .mockImplementationOnce(() => new Promise((resolve) => (resolveFirstFetch = resolve)))
        .mockResolvedValue(settledPayload());
      const apply = vi.fn().mockImplementation(acceptingApply);

      const primary = runReconciliationTrigger(sessionId, "route", {
        apply,
        fetch,
        now: () => nowMs,
      });
      await vi.waitFor(() => expect(fetch).toHaveBeenCalledTimes(1), { timeout: 1000 });

      // The event arrives while the first transport call is still in flight. It cannot wake a
      // retry timer yet, so the episode must carry it into scheduleNextAttempt and skip the old
      // retry deadline once the in-flight call returns unsettled.
      const deferred = runReconciliationTrigger(sessionId, "event", { apply, fetch });
      resolveFirstFetch(unsettledPayload(nowMs, 5, 60_000));

      await vi.waitFor(() => expect(fetch.mock.calls.length).toBeGreaterThanOrEqual(2), { timeout: 1000 });
      await expect(primary).resolves.toMatchObject({ kind: "settled" });
      await expect(deferred).resolves.toMatchObject({ kind: "settled" });
      expect(apply).toHaveBeenCalled();
    } finally {
      vi.useRealTimers();
    }
  });

  it("wakes an active transport when a cross-tab invalidation arrives before it reports unsettled", async () => {
    vi.useFakeTimers();
    try {
      const nowMs = Date.now();
      let resolveFetch: (value: unknown) => void = () => undefined;
      const fetch = vi
        .fn()
        .mockImplementationOnce(() => new Promise((resolve) => (resolveFetch = resolve)))
        .mockResolvedValue(settledPayload());
      const pending = runReconciliationTrigger(sessionId, "event", {
        apply: acceptingApply,
        fetch,
        now: () => nowMs,
      });

      await vi.waitFor(() => expect(fetch).toHaveBeenCalledTimes(1), { timeout: 1000 });
      expect(requestImmediateReconciliationRetry(sessionId)).toBe(true);
      resolveFetch(unsettledPayload(nowMs, 5, 60_000));

      await vi.waitFor(() => expect(fetch).toHaveBeenCalledTimes(2), { timeout: 1000 });
      await expect(pending).resolves.toMatchObject({ kind: "settled" });
    } finally {
      vi.useRealTimers();
    }
  });
});
