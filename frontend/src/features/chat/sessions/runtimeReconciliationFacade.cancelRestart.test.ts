import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createInvalidPayload } from "@/test/utils/raw-boundary";
import { buildSessionId } from "@/test/utils/semantic-type-builders";
import type { RuntimeHistorySettledResponse, RuntimeHistoryUnsettled } from "@/types/api/types.gen";
import { trustedSessionRevision, trustedSettlementGeneration } from "@/types/semantic-types.gen";
import {
  cancelReconciliation,
  enqueueReconciliationTrigger,
  getSessionMutationRecoverySnapshot,
  resetRuntimeReconciliationFacadeForTests,
  startSessionMutationRecoveryProjection,
} from "./runtimeReconciliationFacade";
import { runReconciliationTriggerRequest } from "./runtimeReconciliationFacade.request";
import { acceptingApply, rejectingApply } from "./runtimeReconciliationFacade.test-helpers";
import { resetRuntimeUpgradeOwnerForTests } from "./runtimeReconciliationUpgradeOwner";

const sessionId = buildSessionId("00000000-0000-4000-8000-000000000102");

const settledPayload = (): RuntimeHistorySettledResponse =>
  createInvalidPayload<RuntimeHistorySettledResponse>({
    status: "settled",
    session_id: sessionId,
    revision: trustedSessionRevision(2),
    settlement_generation: trustedSettlementGeneration(3),
    selection: { kind: "empty" },
    messages: [],
    workflow_history: [],
  });

const unsettledPayload = (nowMs: number): RuntimeHistoryUnsettled =>
  createInvalidPayload<RuntimeHistoryUnsettled>({
    status: "unsettled",
    session_id: sessionId,
    retry_deadline_utc: new Date(nowMs + 60_000).toISOString(),
    minimum_retry_after_ms: 5_000,
  });

describe("reconciliation restart after owner cancellation of the retry wait", () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    resetRuntimeReconciliationFacadeForTests();
    resetRuntimeUpgradeOwnerForTests();
    vi.useRealTimers();
  });

  it("fetches and applies settled history for a new request after cancelling during the retry wait", async () => {
    const nowMs = Date.now();
    const fetch = vi.fn().mockResolvedValueOnce(unsettledPayload(nowMs)).mockResolvedValue(settledPayload());
    const apply = vi.fn(acceptingApply);
    const options = { apply, fetch, now: () => nowMs };

    const first = runReconciliationTriggerRequest(sessionId, "event", options);
    await vi.waitFor(() => expect(fetch).toHaveBeenCalledTimes(1));
    await vi.advanceTimersByTimeAsync(0);

    cancelReconciliation(sessionId);
    await vi.advanceTimersByTimeAsync(0);
    expect(fetch).toHaveBeenCalledTimes(1);

    const second = runReconciliationTriggerRequest(sessionId, "visible", options);
    await vi.advanceTimersByTimeAsync(0);

    expect(fetch).toHaveBeenCalledTimes(2);
    expect(await second.outcome).toMatchObject({ kind: "settled" });
    expect(apply).toHaveBeenCalledOnce();
    expect(await first.outcome).toMatchObject({ kind: "owner-cancelled" });
  });

  it("clears the stalled presentation once a restart after a stale rejection is accepted", async () => {
    startSessionMutationRecoveryProjection(sessionId, "event");
    enqueueReconciliationTrigger(sessionId, "event", { apply: rejectingApply, fetch: async () => settledPayload() });
    await vi.waitFor(() => expect(getSessionMutationRecoverySnapshot(sessionId)?.phase).toBe("stalled"));

    enqueueReconciliationTrigger(sessionId, "event", { apply: acceptingApply, fetch: async () => settledPayload() });

    await vi.waitFor(() => expect(getSessionMutationRecoverySnapshot(sessionId)).toBeNull());
  });
});
