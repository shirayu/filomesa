import { beforeEach, describe, expect, it, vi } from "vitest";
import { createInvalidPayload } from "@/test/utils/raw-boundary";
import { buildSessionId } from "@/test/utils/semantic-type-builders";
import type { RuntimeHistorySettledResponse } from "@/types/api/types.gen";
import { trustedSessionRevision, trustedSettlementGeneration } from "@/types/semantic-types.gen";
import type { RuntimeHistoryApplyContext } from "./runtimeHistoryApplyOwner";
import { cancelReconciliation, resetRuntimeReconciliationFacadeForTests } from "./runtimeReconciliationFacade";
import { runReconciliationTrigger } from "./runtimeReconciliationFacade.request";
import { acceptingApply, appliedAckFor } from "./runtimeReconciliationFacade.test-helpers";

const sessionId = buildSessionId("00000000-0000-4000-8000-000000000003");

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

describe("runtime reconciliation facade mutation coverage", () => {
  beforeEach(() => {
    resetRuntimeReconciliationFacadeForTests();
  });

  it("fails the priority assertion if owner cancellation stops winning over a ready result", async () => {
    // This test documents the oracle a mutation must break: swapping the staleness
    // check to run only before the fetch (not also after) would let a cancelled
    // episode still apply a result that arrived after cancellation.
    const apply = vi.fn().mockImplementation(acceptingApply);
    const fetch = vi.fn().mockImplementation(async () => {
      cancelReconciliation(sessionId);
      return settledPayload();
    });

    await runReconciliationTrigger(sessionId, "route", { apply, fetch });
    expect(apply).not.toHaveBeenCalled();
  });

  it("fails the generation assertion if a stale ack were accepted", async () => {
    // Documents the oracle: apply() runs, but if the generation moved on while the
    // reducer was awaited, deliverResult must discard the ack rather than commit it.
    let resolveApply: (value: ReturnType<typeof appliedAckFor>) => void = () => undefined;
    let capturedContext: RuntimeHistoryApplyContext | undefined;
    const apply = vi.fn().mockImplementation(
      (_payload: unknown, context: RuntimeHistoryApplyContext) =>
        new Promise<ReturnType<typeof appliedAckFor>>((resolve) => {
          capturedContext = context;
          resolveApply = resolve;
        }),
    );
    const fetch = vi.fn().mockResolvedValue(settledPayload());
    const onOutcome = vi.fn();

    const pending = runReconciliationTrigger(sessionId, "route", { apply, fetch, onOutcome });
    await vi.waitFor(() => expect(apply).toHaveBeenCalledOnce());
    cancelReconciliation(sessionId);
    if (!capturedContext) throw new Error("apply callback did not capture its context");
    resolveApply(appliedAckFor(capturedContext));

    const outcome = await pending;
    expect(outcome).toEqual({ kind: "owner-cancelled", reason: "stopped" });
  });
});
