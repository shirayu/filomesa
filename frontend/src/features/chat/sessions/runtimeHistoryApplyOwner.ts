import type { RuntimeHistorySettledResponse } from "@/types/api/types.gen";
import type { ReconciliationEpisodeGeneration, SessionId } from "@/types/semantic-types.gen";
import {
  areRemotePresentationIdentitiesEqual,
  createRemotePresentationIdentity,
  type RemotePresentationIdentity,
} from "../facade/remotePresentationContract";
import type { ReconciliationAckResult, ReconciliationTriggerReason } from "./runtimeReconciliationFacade";

/**
 * The exact identity/generation the reconciliation facade created for this attempt (Task 01-04).
 * Every apply owner must reject any ack it cannot prove matches `settledIdentity` and
 * `episodeGeneration` exactly; it must never derive an ack from `reconciliationTriggerReason` alone.
 */
export interface RuntimeHistoryApplyContext {
  readonly reconciliationTriggerReason: ReconciliationTriggerReason;
  readonly settledIdentity: RemotePresentationIdentity;
  readonly episodeGeneration: ReconciliationEpisodeGeneration;
}

/**
 * The single visible-tree/selection/revision commit owner for a session, registered by the
 * mounted session-history effect. The reconciliation facade has no access to React state; it
 * requests the commit through this registry and receives back whether this exact settled identity
 * is the one the owner actually committed (or already held), instead of acknowledging on transport
 * receipt alone.
 */
export type RuntimeHistoryApplyOwner = (
  payload: RuntimeHistorySettledResponse,
  context: RuntimeHistoryApplyContext,
) => ReconciliationAckResult;

const owners = new Map<SessionId, RuntimeHistoryApplyOwner>();

/**
 * Registers the current apply owner for a session. A later registration for the same session
 * replaces the previous one (session remount, effect re-run); callers must unregister on cleanup
 * so a stale owner from an unmounted page never claims a later settlement's ack.
 */
export const registerRuntimeHistoryApplyOwner = (
  sessionId: SessionId,
  owner: RuntimeHistoryApplyOwner,
): (() => void) => {
  owners.set(sessionId, owner);
  return () => {
    if (owners.get(sessionId) === owner) {
      owners.delete(sessionId);
    }
  };
};

/**
 * Requests the registered owner to commit a settled payload and reports its ack. No registered
 * owner (no mounted page history effect for this session) is a non-accept, never a silent
 * unconditional success: the caller must treat this as owner-cancelled rather than falsely
 * delivered.
 */
export const requestRuntimeHistoryApply = (
  sessionId: SessionId,
  payload: RuntimeHistorySettledResponse,
  context: RuntimeHistoryApplyContext,
): ReconciliationAckResult => {
  const payloadIdentity = createRemotePresentationIdentity(payload);
  if (
    payloadIdentity.session !== sessionId ||
    !areRemotePresentationIdentitiesEqual(payloadIdentity, context.settledIdentity)
  ) {
    return {
      accepted: false,
      rejectionReason: "stale",
      settledIdentity: context.settledIdentity,
      episodeGeneration: context.episodeGeneration,
    };
  }
  const owner = owners.get(sessionId);
  if (!owner) {
    return {
      accepted: false,
      rejectionReason: "owner-missing",
      settledIdentity: context.settledIdentity,
      episodeGeneration: context.episodeGeneration,
    };
  }
  return owner(payload, context);
};

export const resetRuntimeHistoryApplyOwnerForTests = (): void => {
  owners.clear();
};
