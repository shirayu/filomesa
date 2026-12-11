import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createInvalidPayload } from "@/test/utils/raw-boundary";
import { buildSessionId } from "@/test/utils/semantic-type-builders";
import type { RuntimeHistorySettledResponse, RuntimeHistoryUnsettled } from "@/types/api/types.gen";
import { trustedSessionRevision, trustedSettlementGeneration } from "@/types/semantic-types.gen";
import type { RuntimeHistoryApplyContext } from "./runtimeHistoryApplyOwner";
import { cancelReconciliation, resetRuntimeReconciliationFacadeForTests } from "./runtimeReconciliationFacade";
import { runReconciliationTriggerRequest } from "./runtimeReconciliationFacade.request";
import { acceptingApply } from "./runtimeReconciliationFacade.test-helpers";
import { resetRuntimeUpgradeOwnerForTests } from "./runtimeReconciliationUpgradeOwner";

const sessionId = buildSessionId("00000000-0000-4000-8000-000000000101");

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

const unsettledPayload = (nowMs: number, minimumRetryAfterMs = 5, deadlineOffsetMs = 10_000): RuntimeHistoryUnsettled =>
  createInvalidPayload<RuntimeHistoryUnsettled>({
    status: "unsettled",
    session_id: sessionId,
    retry_deadline_utc: new Date(nowMs + deadlineOffsetMs).toISOString(),
    minimum_retry_after_ms: minimumRetryAfterMs,
  });

afterEach(() => {
  resetRuntimeReconciliationFacadeForTests();
  resetRuntimeUpgradeOwnerForTests();
});

/**
 * Builds the three-caller matrix: a primary caller starts the episode, a transient response arms
 * the retry timer, a "wake" caller wakes that timer, and (before the woken attempt clears
 * `inFlight`) a "deferred" caller registers as the episode's latest deferred trigger. All three
 * callers are requests returned by `runReconciliationTriggerRequest`, each holding its own
 * caller-local lease.
 */
const buildThreeCallerMatrix = async () => {
  const nowMs = Date.now();
  const applyCalls: RuntimeHistorySettledResponse[] = [];
  const apply = (payload: RuntimeHistorySettledResponse, context: RuntimeHistoryApplyContext) => {
    applyCalls.push(payload);
    return acceptingApply(payload, context);
  };
  const fetch = vi.fn().mockResolvedValueOnce(unsettledPayload(nowMs)).mockResolvedValue(settledPayload());

  const primary = runReconciliationTriggerRequest(sessionId, "route", { apply, fetch, now: () => nowMs });

  // Let the first attempt resolve unsettled and its retry timer get armed (the real setTimeout
  // registration happens on a microtask after the fetch promise settles).
  await vi.waitFor(() => expect(fetch).toHaveBeenCalledTimes(1), { timeout: 1000 });
  await vi.advanceTimersByTimeAsync(0);

  const wake = runReconciliationTriggerRequest(sessionId, "visible", { apply, fetch });
  // The deferred caller must register before the woken attempt's microtask clears `inFlight`, so
  // it lands in the `inFlight` branch as the latest deferred trigger rather than starting a second
  // episode.
  const deferred = runReconciliationTriggerRequest(sessionId, "event", { apply, fetch });

  return { primary, wake, deferred, fetch, applyCalls };
};

const abortOrders = [
  ["primary", "wake", "deferred"],
  ["primary", "deferred", "wake"],
  ["wake", "primary", "deferred"],
  ["wake", "deferred", "primary"],
  ["deferred", "primary", "wake"],
  ["deferred", "wake", "primary"],
] as const satisfies ReadonlyArray<readonly ["primary" | "wake" | "deferred", ...("primary" | "wake" | "deferred")[]]>;

describe("runtime reconciliation facade caller lease ownership", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it.each(abortOrders)(
    "stops transport, timer, and apply-owner reach after all three callers abort in order %s %s %s",
    async (...order) => {
      const { primary, wake, deferred, fetch, applyCalls } = await buildThreeCallerMatrix();
      const requestsByRole = { primary, wake, deferred };

      // All three callers abort back-to-back within the same turn, before the still-in-flight
      // settled result (already resolved by the woken retry attempt) reaches any of them: the
      // regression this guards is exactly the rev6 blocker, where the transport still delivered to
      // the apply owner after every caller's abort had already run.
      for (const role of order) {
        requestsByRole[role].cancel();
      }
      await vi.advanceTimersByTimeAsync(0);

      const [outcomePrimary, outcomeWake, outcomeDeferred] = await Promise.all([
        primary.outcome,
        wake.outcome,
        deferred.outcome,
      ]);

      expect(outcomePrimary.kind).toBe("owner-cancelled");
      expect(outcomeWake.kind).toBe("owner-cancelled");
      expect(outcomeDeferred.kind).toBe("owner-cancelled");
      expect(applyCalls).toHaveLength(0);

      // No pending retry timer remains: advancing time triggers no further fetch.
      const callsBeforeAdvance = fetch.mock.calls.length;
      await vi.advanceTimersByTimeAsync(60_000);
      expect(fetch.mock.calls.length).toBe(callsBeforeAdvance);
    },
  );

  it("keeps the episode alive for remaining callers when only the primary caller aborts", async () => {
    const { primary, wake, deferred, applyCalls } = await buildThreeCallerMatrix();

    primary.cancel();
    await vi.advanceTimersByTimeAsync(0);

    const [outcomeWake, outcomeDeferred] = await Promise.all([wake.outcome, deferred.outcome]);
    expect(outcomeWake.kind).toBe("settled");
    expect(outcomeDeferred.kind).toBe("settled");
    expect(applyCalls.length).toBeGreaterThan(0);
    await expect(primary.outcome).resolves.toEqual({ kind: "owner-cancelled", reason: "stale-generation" });
  });

  it("keeps the episode alive for remaining callers when only the timer-wake caller aborts", async () => {
    const { primary, wake, deferred, applyCalls } = await buildThreeCallerMatrix();

    wake.cancel();
    await vi.advanceTimersByTimeAsync(0);

    const [outcomePrimary, outcomeDeferred] = await Promise.all([primary.outcome, deferred.outcome]);
    expect(outcomePrimary.kind).toBe("settled");
    expect(outcomeDeferred.kind).toBe("settled");
    expect(applyCalls.length).toBeGreaterThan(0);
    await expect(wake.outcome).resolves.toEqual({ kind: "owner-cancelled", reason: "stale-generation" });
  });

  it("keeps the episode alive for remaining callers when only the deferred caller aborts", async () => {
    const { primary, wake, deferred, applyCalls } = await buildThreeCallerMatrix();

    deferred.cancel();
    await vi.advanceTimersByTimeAsync(0);

    const [outcomePrimary, outcomeWake] = await Promise.all([primary.outcome, wake.outcome]);
    expect(outcomePrimary.kind).toBe("settled");
    expect(outcomeWake.kind).toBe("settled");
    expect(applyCalls.length).toBeGreaterThan(0);
    await expect(deferred.outcome).resolves.toEqual({ kind: "owner-cancelled", reason: "stale-generation" });
  });

  it("does not let a late runtime settlement after zero-caller stop reach the apply owner", async () => {
    let resolveFetch: (value: unknown) => void = () => undefined;
    const applyCalls: RuntimeHistorySettledResponse[] = [];
    const apply = (payload: RuntimeHistorySettledResponse, context: RuntimeHistoryApplyContext) => {
      applyCalls.push(payload);
      return acceptingApply(payload, context);
    };
    const fetch = vi.fn().mockImplementation(() => new Promise((resolve) => (resolveFetch = resolve)));

    const only = runReconciliationTriggerRequest(sessionId, "route", { apply, fetch });
    only.cancel();
    resolveFetch(settledPayload());

    const outcome = await only.outcome;
    expect(outcome).toEqual({ kind: "owner-cancelled", reason: "stale-generation" });
    expect(applyCalls).toHaveLength(0);
  });

  it("lifecycle hard cancel stops the episode even while multiple caller leases are still active", async () => {
    const { primary, wake, deferred, applyCalls } = await buildThreeCallerMatrix();

    cancelReconciliation(sessionId);
    await vi.advanceTimersByTimeAsync(0);

    const [outcomePrimary, outcomeWake, outcomeDeferred] = await Promise.all([
      primary.outcome,
      wake.outcome,
      deferred.outcome,
    ]);
    expect(outcomePrimary).toEqual({ kind: "owner-cancelled", reason: "stopped" });
    expect(outcomeWake).toEqual({ kind: "owner-cancelled", reason: "stopped" });
    expect(outcomeDeferred).toEqual({ kind: "owner-cancelled", reason: "stopped" });
    expect(applyCalls).toHaveLength(0);
  });

  it("does not cancel a later trigger from a request whose own outcome already settled", async () => {
    const apply = vi.fn().mockImplementation(acceptingApply);
    const first = runReconciliationTriggerRequest(sessionId, "route", {
      apply,
      fetch: vi.fn().mockResolvedValue(settledPayload(1)),
    });
    await first.outcome;

    const fetch = vi.fn().mockResolvedValue(settledPayload(2));
    const second = runReconciliationTriggerRequest(sessionId, "route", { apply, fetch });

    // A stale cancel() call from the already-settled first request must be a no-op: it must not
    // reach into whatever episode/generation is now active.
    first.cancel();

    const outcome = await second.outcome;
    expect(outcome).toEqual({ kind: "settled", payload: settledPayload(2) });
  });
});
