import { afterEach, describe, expect, it, vi } from "vitest";
import {
  buildReconciliationEpisodeGeneration,
  buildSessionId,
  buildSessionRevision,
  buildSettlementGeneration,
} from "@/test/utils/semantic-type-builders";
import type { RecoveryProjectionOutcome } from "./runtimeReconciliationFacade";
import {
  clearSessionMutationRecoveryProjection,
  finishSessionMutationRecoveryProjection,
  getSessionMutationRecoverySnapshot,
  resetRuntimeReconciliationFacadeForTests,
  stallSessionMutationRecoveryProjection,
  startSessionMutationRecoveryProjection,
  subscribeSessionMutationRecovery,
} from "./runtimeReconciliationFacade";
import { recoveryProjectionTransitionFixture } from "./runtimeReconciliationFacade.projection.fixture";

const sessionId = buildSessionId("recovery-projection-session");
const identity = {
  session: sessionId,
  revision: buildSessionRevision(1),
  settlementGeneration: buildSettlementGeneration(1),
  selection: { kind: "empty" as const },
};
const appliedOutcome: RecoveryProjectionOutcome = {
  kind: "accepted-applied",
  acknowledgment: {
    accepted: true,
    disposition: "applied",
    settledIdentity: identity,
    episodeGeneration: buildReconciliationEpisodeGeneration(1),
  },
};
const pendingOutcome: RecoveryProjectionOutcome = {
  kind: "accepted-pending",
  acknowledgment: {
    accepted: true,
    disposition: "pending",
    settledIdentity: identity,
    pendingSnapshotIdentity: identity,
    episodeGeneration: buildReconciliationEpisodeGeneration(1),
  },
};
const terminalOutcome: RecoveryProjectionOutcome = {
  kind: "terminal",
  outcome: { kind: "terminal-handoff", handoff: { kind: "auth-required" } },
};

const projectionOutcomeFor = (kind: string): RecoveryProjectionOutcome => {
  if (kind === "accepted-applied") return appliedOutcome;
  if (kind === "accepted-pending") return pendingOutcome;
  return terminalOutcome;
};

afterEach(() => resetRuntimeReconciliationFacadeForTests());

describe("runtime recovery projection", () => {
  it.each(recoveryProjectionTransitionFixture)("keeps the $name contract", (transition) => {
    startSessionMutationRecoveryProjection(sessionId, "event");
    if (transition.outcome !== undefined) {
      finishSessionMutationRecoveryProjection(sessionId, projectionOutcomeFor(transition.outcome));
    }
    if (transition.stall) stallSessionMutationRecoveryProjection(sessionId);
    if (transition.clear) clearSessionMutationRecoveryProjection(sessionId);
    const snapshot = getSessionMutationRecoverySnapshot(sessionId);
    expect(snapshot?.state ?? null).toBe(transition.expected.state);
    expect(snapshot?.phase ?? null).toBe("phase" in transition.expected ? transition.expected.phase : null);
  });

  it("returns a stable snapshot and notifies only for semantic transitions", () => {
    const listener = vi.fn();
    const unsubscribe = subscribeSessionMutationRecovery(sessionId, listener);
    expect(getSessionMutationRecoverySnapshot(sessionId)).toBeNull();

    startSessionMutationRecoveryProjection(sessionId, "event");
    const first = getSessionMutationRecoverySnapshot(sessionId);
    startSessionMutationRecoveryProjection(sessionId, "event");
    const second = getSessionMutationRecoverySnapshot(sessionId);
    expect(second).toBe(first);
    expect(listener).toHaveBeenCalledOnce();

    startSessionMutationRecoveryProjection(sessionId, "visible");
    expect(getSessionMutationRecoverySnapshot(sessionId)).not.toBe(first);
    expect(listener).toHaveBeenCalledTimes(2);

    stallSessionMutationRecoveryProjection(sessionId);
    expect(getSessionMutationRecoverySnapshot(sessionId)?.phase).toBe("stalled");
    expect(listener).toHaveBeenCalledTimes(3);
    stallSessionMutationRecoveryProjection(sessionId);
    expect(listener).toHaveBeenCalledTimes(3);
    startSessionMutationRecoveryProjection(sessionId, "visible");
    expect(getSessionMutationRecoverySnapshot(sessionId)?.phase).toBe("in-progress");
    expect(listener).toHaveBeenCalledTimes(4);
    finishSessionMutationRecoveryProjection(sessionId, terminalOutcome);
    expect(getSessionMutationRecoverySnapshot(sessionId)).toBeNull();
    expect(listener).toHaveBeenCalledTimes(5);
    unsubscribe();
  });
});
