/**
 * Production evaluator for the remote presentation contract fixture
 * (`remotePresentationContract.ts`). The fixture is a
 * one-directional oracle: this module implements the gate the fixture
 * describes, it never redefines the case table itself.
 */
import {
  REMOTE_PRESENTATION_SAFE_CASES,
  type RemotePresentationGraphShapeKind,
  type RemotePresentationOutcomeKind,
  type RemotePresentationUnsafeReasonKind,
} from "./remotePresentationContract";

export interface RemotePresentationGateInput {
  /** Unsafe reasons observed for the tab right now. Any non-empty set forces unsafe-non-effect-pending. */
  readonly unsafeReasons: ReadonlySet<RemotePresentationUnsafeReasonKind>;
  readonly graphShape: RemotePresentationGraphShapeKind;
  readonly scrollFollowing: boolean;
  readonly forcePending?: boolean;
}

/**
 * Evaluates the visible-apply safety gate against the current tab state. Any
 * unsafe reason short-circuits to the fixture's unsafe outcome regardless of
 * graph/scroll; otherwise the safe table (sourced from the fixture, not re-derived) decides
 * between immediate apply and pending-with-affordance.
 */
export const evaluateRemotePresentationGate = ({
  unsafeReasons,
  graphShape,
  scrollFollowing,
  forcePending = false,
}: RemotePresentationGateInput): RemotePresentationOutcomeKind => {
  if (unsafeReasons.size > 0) {
    return "unsafe-non-effect-pending";
  }
  if (forcePending) return "pending-with-apply-affordance";
  const safeCase = REMOTE_PRESENTATION_SAFE_CASES.find(
    (row) => row.graphShape === graphShape && row.scrollFollowing === scrollFollowing,
  );
  if (!safeCase) {
    throw new Error("remote presentation gate: no matching safe case for the given graph/scroll combination");
  }
  return safeCase.outcome;
};
