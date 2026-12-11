import type { ReconciliationEpisodeGeneration } from "@/types/semantic-types.gen";
import {
  areRemotePresentationIdentitiesEqual,
  type RemotePresentationIdentity,
} from "../facade/remotePresentationContract";
import type { RuntimeHistoryApplyContext } from "./runtimeHistoryApplyOwner";
import type { ReconciliationOutcome } from "./runtimeReconciliationAttempt";

/**
 * The exact reconciliation acknowledgment union (Task 01-04). Every branch carries the settled
 * identity and episode generation the facade created for this attempt, so an ack can never be
 * reduced to a boolean or inferred from transport completion alone. `disposition: "applied"` is
 * the only branch allowed to commit the revision and reopen the persisted mutation gate;
 * `disposition: "pending"` additionally carries the exact identity handed to the pending `Apply`
 * owner. A rejected ack still carries `settledIdentity`/`episodeGeneration` so a caller can prove
 * which attempt it is refusing.
 */
export type ReconciliationAckResult =
  | {
      readonly accepted: true;
      readonly disposition: "applied";
      readonly settledIdentity: RemotePresentationIdentity;
      readonly episodeGeneration: ReconciliationEpisodeGeneration;
    }
  | {
      readonly accepted: true;
      readonly disposition: "pending";
      readonly settledIdentity: RemotePresentationIdentity;
      readonly pendingSnapshotIdentity: RemotePresentationIdentity;
      readonly episodeGeneration: ReconciliationEpisodeGeneration;
    }
  | {
      readonly accepted: false;
      /**
       * `"contract-conflict"` is a same-clock (identical revision and settlement generation) but
       * different-selection settled identity: this can never be a legitimate transport race, so it
       * is a contract failure the episode must terminal-handoff with, not a silent stale-generation
       * retry target. `"owner-missing"` is no registered apply owner for the session (no mounted
       * page history effect). Any other non-accept (stale/superseded identity) is `"stale"` and
       * stays a retryable owner-cancelled outcome.
       */
      readonly rejectionReason: "stale" | "owner-missing" | "contract-conflict";
      readonly settledIdentity: RemotePresentationIdentity;
      readonly episodeGeneration: ReconciliationEpisodeGeneration;
    };

export type ReconciliationAppliedAck = Extract<ReconciliationAckResult, { disposition: "applied" }>;

export const createAppliedAck = (context: RuntimeHistoryApplyContext): ReconciliationAppliedAck => ({
  accepted: true,
  disposition: "applied",
  settledIdentity: context.settledIdentity,
  episodeGeneration: context.episodeGeneration,
});

export const isExactAppliedAck = (
  ack: ReconciliationAckResult,
  context: RuntimeHistoryApplyContext,
): ack is ReconciliationAppliedAck =>
  ack.accepted === true &&
  ack.disposition === "applied" &&
  ack.episodeGeneration === context.episodeGeneration &&
  areRemotePresentationIdentitiesEqual(ack.settledIdentity, context.settledIdentity);

/**
 * Checks an ack's carried identity/generation against the exact context the facade handed to
 * `apply` for this attempt. Any mismatch (a stale owner echoing an earlier identity, or a
 * fabricated ack) is treated the same as an explicit rejection: it must never be allowed to commit
 * or advance `lastAppliedGeneration`.
 */
const ackMatchesContext = (ack: ReconciliationAckResult, context: RuntimeHistoryApplyContext): boolean => {
  if (
    ack.episodeGeneration !== context.episodeGeneration ||
    !areRemotePresentationIdentitiesEqual(ack.settledIdentity, context.settledIdentity)
  ) {
    return false;
  }
  return (
    ack.accepted !== true ||
    ack.disposition !== "pending" ||
    areRemotePresentationIdentitiesEqual(ack.pendingSnapshotIdentity, context.settledIdentity)
  );
};

/**
 * Classifies a settled ack into the outcome `deliverResult` must emit for a non-accepted attempt:
 * `null` means the ack is an exact `applied` match and the caller should proceed with its own
 * accepted-path bookkeeping instead. Every other case (mismatched identity/generation even on a
 * claimed acceptance, an explicit rejection, or a same-clock-selection contract conflict) resolves
 * to a specific non-accept outcome; none of them may be treated as a delivered settlement.
 */
export const classifyAckOutcome = (
  ack: ReconciliationAckResult,
  context: RuntimeHistoryApplyContext,
): ReconciliationOutcome | null => {
  if (ack.accepted && ack.disposition === "applied" && ackMatchesContext(ack, context)) {
    return null;
  }
  if (ack.accepted && ack.disposition === "pending" && ackMatchesContext(ack, context)) {
    return null;
  }
  if (!ack.accepted && ack.rejectionReason === "contract-conflict") {
    // Same clock (identical revision and settlement generation) but a different selection: not a
    // transport race, so the episode terminal-handoffs with a contract failure and the gate stays
    // closed instead of silently retrying as though this were a superseded identity.
    return {
      kind: "terminal-handoff",
      handoff: { kind: "contract-failure", cause: "same-clock-selection-conflict" },
    };
  }
  // Covers: an explicit "stale"/"owner-missing" rejection, an accepted "pending" ack (not a
  // terminal delivery for this outcome type), and an ack that claims acceptance but does not match
  // this exact attempt's identity/generation - none of those may be trusted as a real transition.
  return { kind: "owner-cancelled", reason: "stale-generation" };
};
