import type { RuntimeHistoryApplyContext } from "./runtimeHistoryApplyOwner";
import type { ReconciliationAckResult } from "./runtimeReconciliationFacade";

/**
 * Test-only `apply` callback that always echoes back an exact `disposition: "applied"` ack for
 * whatever context the facade handed it. Most facade/episode-level tests only need to know that a
 * settled payload was accepted; they are not exercising the apply-owner's own identity/generation
 * proof (covered separately by `runtimeHistoryApplyOwner.test.ts` and
 * `useChatPageEffects.sessionHistory.applyOwner.test.ts`).
 */
export const acceptingApply = (_payload: unknown, context: RuntimeHistoryApplyContext): ReconciliationAckResult => ({
  accepted: true,
  disposition: "applied",
  settledIdentity: context.settledIdentity,
  episodeGeneration: context.episodeGeneration,
});

/** Test-only `apply` callback that always rejects with `"stale"`, echoing the given context. */
export const rejectingApply = (_payload: unknown, context: RuntimeHistoryApplyContext): ReconciliationAckResult => ({
  accepted: false,
  rejectionReason: "stale",
  settledIdentity: context.settledIdentity,
  episodeGeneration: context.episodeGeneration,
});

/** Test-only `apply` callback that always rejects with `"contract-conflict"`, echoing the context. */
export const contractConflictApply = (
  _payload: unknown,
  context: RuntimeHistoryApplyContext,
): ReconciliationAckResult => ({
  accepted: false,
  rejectionReason: "contract-conflict",
  settledIdentity: context.settledIdentity,
  episodeGeneration: context.episodeGeneration,
});

/** Builds an exact `disposition: "applied"` ack for a caller that wants to assert on the ack value directly. */
export const appliedAckFor = (context: RuntimeHistoryApplyContext): ReconciliationAckResult => ({
  accepted: true,
  disposition: "applied",
  settledIdentity: context.settledIdentity,
  episodeGeneration: context.episodeGeneration,
});
