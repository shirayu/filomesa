/** Independent contract fixture for remote change presentation and safety-gate inputs. */

import type { RuntimeHistorySettledResponse } from "@/types/api/types.gen";
import type { SessionId, SessionRevision, SettlementGeneration } from "@/types/semantic-types.gen";

export type {
  RemotePresentationContextKind,
  RemotePresentationExpectationCase,
  RemotePresentationExpectationConsumer,
  RemotePresentationExpectationInputKind,
  RemotePresentationExpectationSlug,
  RemotePresentationExpectedAction,
  RemotePresentationOwnerKind,
  RemotePresentationPendingProvenance,
  RemotePresentationProvenance,
  RemotePresentationProvenanceKind,
  RemotePresentationTransitionCase,
  RemotePresentationTransitionKind,
} from "./remotePresentationProvenanceContract";
export {
  isAllowedRemotePresentationTransition,
  isRemotePresentationExpectationCase,
  isRemotePresentationPendingProvenance,
  isRemotePresentationProvenance,
  REMOTE_PRESENTATION_EXPECTATION_CASES,
  REMOTE_PRESENTATION_EXPECTATION_CONSUMER_KINDS,
  REMOTE_PRESENTATION_EXPECTATION_INPUT_KINDS,
  REMOTE_PRESENTATION_EXPECTATION_SLUGS,
  REMOTE_PRESENTATION_EXPECTED_ACTION_KINDS,
  REMOTE_PRESENTATION_OWNER_KINDS,
  REMOTE_PRESENTATION_PROVENANCE,
  REMOTE_PRESENTATION_PROVENANCE_KINDS,
  REMOTE_PRESENTATION_TRANSITION_CASES,
  REMOTE_PRESENTATION_TRANSITION_KINDS,
} from "./remotePresentationProvenanceContract";

/** Stable keys for the unsafe preconditions in `docs/README.md` order. */
export const REMOTE_PRESENTATION_UNSAFE_REASON_KINDS = [
  "in-flight-stream",
  "in-flight-persisted-mutation",
  "dirty-optimistic",
  "message-edit-draft",
  "just-finished-awaiting-reconciliation",
] as const;

export type RemotePresentationUnsafeReasonKind = (typeof REMOTE_PRESENTATION_UNSAFE_REASON_KINDS)[number];

/** Visible-apply outcome vocabulary. Closed: no other outcome may be produced. */
export const REMOTE_PRESENTATION_OUTCOME_KINDS = [
  "immediate-apply-no-indicator",
  "pending-with-apply-affordance",
  "unsafe-non-effect-pending",
] as const;

export type RemotePresentationOutcomeKind = (typeof REMOTE_PRESENTATION_OUTCOME_KINDS)[number];

export interface RemotePresentationUnsafeCase {
  readonly caseSlug: `unsafe.${RemotePresentationUnsafeReasonKind}`;
  readonly unsafeReasonKind: RemotePresentationUnsafeReasonKind;
  readonly outcome: Extract<RemotePresentationOutcomeKind, "unsafe-non-effect-pending">;
  readonly description: string;
}

/**
 * Any unsafe reason forces the same outcome regardless of graph/scroll state:
 * visible tree, active branch, stream buffer, and operation state are
 * unchanged, and the latest settled snapshot is sent to pending.
 */
export const REMOTE_PRESENTATION_UNSAFE_CASES: readonly RemotePresentationUnsafeCase[] =
  REMOTE_PRESENTATION_UNSAFE_REASON_KINDS.map(
    (unsafeReasonKind): RemotePresentationUnsafeCase => ({
      caseSlug: `unsafe.${unsafeReasonKind}`,
      unsafeReasonKind,
      outcome: "unsafe-non-effect-pending",
      description: `${unsafeReasonKind} makes visible apply unsafe; the visible tree, active branch, stream buffer, and operation state are non-effect and the latest settled snapshot is sent to pending.`,
    }),
  );

export const REMOTE_PRESENTATION_GRAPH_SHAPE_KINDS = [
  "initial-hydration",
  "identity-preserving-descendant-append",
  "other",
] as const;

export type RemotePresentationGraphShapeKind = (typeof REMOTE_PRESENTATION_GRAPH_SHAPE_KINDS)[number];

export interface RemotePresentationSafeCase {
  readonly caseSlug: `safe.graph-${RemotePresentationGraphShapeKind}.scroll-${"follow" | "not-follow"}`;
  readonly graphShape: RemotePresentationGraphShapeKind;
  readonly scrollFollowing: boolean;
  readonly outcome: RemotePresentationOutcomeKind;
  readonly description: string;
}

/**
 * Safe graph/scroll table. Initial hydration and an identity-preserving descendant append may be
 * applied while following the bottom. Every other graph shape preserves the current branch and
 * exposes a pending snapshot with an apply affordance.
 */
export const REMOTE_PRESENTATION_SAFE_CASES: readonly RemotePresentationSafeCase[] = [
  {
    caseSlug: "safe.graph-initial-hydration.scroll-follow",
    graphShape: "initial-hydration",
    scrollFollowing: true,
    outcome: "immediate-apply-no-indicator",
    description: "The first verified settled graph is applied because the tab has no visible reading context.",
  },
  {
    caseSlug: "safe.graph-initial-hydration.scroll-not-follow",
    graphShape: "initial-hydration",
    scrollFollowing: false,
    outcome: "pending-with-apply-affordance",
    description: "The detached scroll position is preserved; a pending snapshot and apply affordance are shown.",
  },
  {
    caseSlug: "safe.graph-identity-preserving-descendant-append.scroll-follow",
    graphShape: "identity-preserving-descendant-append",
    scrollFollowing: true,
    outcome: "immediate-apply-no-indicator",
    description: "The unchanged visible graph and its single descendant path are applied immediately.",
  },
  {
    caseSlug: "safe.graph-identity-preserving-descendant-append.scroll-not-follow",
    graphShape: "identity-preserving-descendant-append",
    scrollFollowing: false,
    outcome: "pending-with-apply-affordance",
    description: "Visible branch/scroll are preserved; a pending snapshot and apply affordance are shown.",
  },
  {
    caseSlug: "safe.graph-other.scroll-follow",
    graphShape: "other",
    scrollFollowing: true,
    outcome: "pending-with-apply-affordance",
    description: "An unproved or replacing graph preserves the visible branch and becomes pending.",
  },
  {
    caseSlug: "safe.graph-other.scroll-not-follow",
    graphShape: "other",
    scrollFollowing: false,
    outcome: "pending-with-apply-affordance",
    description: "An unproved or replacing graph preserves the visible branch and scroll position.",
  },
];

interface RemotePresentationStateContract {
  readonly tabLocal: true;
  readonly persisted: false;
  readonly crossTabEventSource: false;
  readonly indicatorSourceOfTruth: "settled-snapshot-comparison";
}

/** Consumers must not persist these values or publish them as cross-tab payloads. */
export const REMOTE_PRESENTATION_STATE_CONTRACT: RemotePresentationStateContract = {
  tabLocal: true,
  persisted: false,
  crossTabEventSource: false,
  indicatorSourceOfTruth: "settled-snapshot-comparison",
};

/** Distinct snapshot identities kept separate by the presentation contract. */
export const REMOTE_PRESENTATION_SNAPSHOT_KINDS = [
  "canonical-query-snapshot",
  "visible-snapshot",
  "pending-settled-snapshot",
] as const;

export type RemotePresentationSnapshotKind = (typeof REMOTE_PRESENTATION_SNAPSHOT_KINDS)[number];

/**
 * The identity required before a settled runtime snapshot may be accepted for
 * presentation. Every field is part of the proof; revision ordering is not a
 * substitute for settlement generation or canonical selection.
 */
export interface RemotePresentationIdentity {
  readonly session: SessionId;
  readonly revision: SessionRevision;
  readonly settlementGeneration: SettlementGeneration;
  readonly selection: RuntimeHistorySettledResponse["selection"];
}

export type AcceptedRemotePresentationIdentity = RemotePresentationIdentity;

/** Raw boundary shape used by callers before the required generation is proved. */
export type RemotePresentationIdentityCandidate = Omit<AcceptedRemotePresentationIdentity, "settlementGeneration"> & {
  readonly settlementGeneration?: AcceptedRemotePresentationIdentity["settlementGeneration"];
};

const REMOTE_PRESENTATION_IDENTITY_OUTCOME_KINDS = [
  "accepted",
  "missing-settlement-generation",
  "identity-mismatch",
  "contract-conflict",
  "older",
  "newer",
] as const;

export type RemotePresentationIdentityOutcome = (typeof REMOTE_PRESENTATION_IDENTITY_OUTCOME_KINDS)[number];

const compareIdentityClock = (
  candidate: AcceptedRemotePresentationIdentity,
  expected: AcceptedRemotePresentationIdentity,
): -1 | 0 | 1 => {
  if (candidate.settlementGeneration < expected.settlementGeneration) {
    return -1;
  }
  if (candidate.settlementGeneration > expected.settlementGeneration) {
    return 1;
  }
  if (candidate.revision < expected.revision) {
    return -1;
  }
  if (candidate.revision > expected.revision) {
    return 1;
  }
  return 0;
};

const isSameSelection = (
  candidate: RuntimeHistorySettledResponse["selection"],
  expected: RuntimeHistorySettledResponse["selection"],
): boolean => {
  if (candidate.kind === "empty") return expected.kind === "empty";
  return expected.kind === "selected-leaf" && candidate.message_id === expected.message_id;
};

export const createRemotePresentationIdentity = (
  payload: Pick<RuntimeHistorySettledResponse, "session_id" | "revision" | "settlement_generation" | "selection">,
): RemotePresentationIdentity => ({
  session: payload.session_id,
  revision: payload.revision,
  settlementGeneration: payload.settlement_generation,
  selection: payload.selection,
});

/**
 * Compares a candidate with the identity currently owned by the visible tab.
 * Missing generation is checked before equality so `undefined === undefined`
 * can never produce an accepted result. Clock ordering is only a stale/newer
 * classification; it never widens the strict accepted identity.
 */
export const compareAcceptedRemotePresentationIdentity = (
  candidate: RemotePresentationIdentityCandidate,
  expected: RemotePresentationIdentityCandidate,
): RemotePresentationIdentityOutcome => {
  if (candidate.settlementGeneration === undefined || expected.settlementGeneration === undefined) {
    return "missing-settlement-generation";
  }

  if (candidate.session !== expected.session) {
    return "identity-mismatch";
  }

  const candidateWithGeneration: AcceptedRemotePresentationIdentity = {
    ...candidate,
    settlementGeneration: candidate.settlementGeneration,
  };
  const expectedWithGeneration: AcceptedRemotePresentationIdentity = {
    ...expected,
    settlementGeneration: expected.settlementGeneration,
  };
  const clockComparison = compareIdentityClock(candidateWithGeneration, expectedWithGeneration);
  if (clockComparison === 0) {
    if (!isSameSelection(candidate.selection, expected.selection)) {
      return "contract-conflict";
    }
    return "accepted";
  }
  return clockComparison < 0 ? "older" : "newer";
};

/**
 * Exact equality for an accepted identity. This is the shared comparison used by acceptance
 * boundaries; ordering alone is not sufficient because selection is part of the identity.
 */
export const areRemotePresentationIdentitiesEqual = (
  candidate: RemotePresentationIdentity,
  expected: RemotePresentationIdentity,
): boolean => compareAcceptedRemotePresentationIdentity(candidate, expected) === "accepted";

/**
 * Title-only equivalence may preserve the visible graph only when the complete
 * session/selection identity and settlement generation are present and the
 * generation is exactly equal. A different generation is not a title-only
 * proof, even when its revision is newer or older.
 */
export const isAcceptedRemotePresentationTitleOnlyEquivalent = (
  candidate: RemotePresentationIdentityCandidate,
  expected: RemotePresentationIdentityCandidate,
): boolean =>
  candidate.settlementGeneration !== undefined &&
  expected.settlementGeneration !== undefined &&
  candidate.session === expected.session &&
  isSameSelection(candidate.selection, expected.selection) &&
  candidate.settlementGeneration === expected.settlementGeneration;
