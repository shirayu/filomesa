/**
 * Independent contract fixture for revision freshness and pending
 * handoff). This module is the stable, independent oracle for how a
 * cross-tab mutation hint or a 409 conflict must unknown the session
 * revision, close the persisted mutation gate, and hand off to the G5
 * settled-apply contract owned by `remotePresentationContract.ts`.
 *
 * It does not implement the gate; production callers wire to these outcomes,
 * and the presentation layer consumes the pending handoff fields as a
 * one-directional oracle. The 409-ordering characterization and the
 * display/recovery effect-port split are independent inputs this
 * fixture cross-checks against, not the source of its expected values.
 */

import { CHAT_SESSION_CHANGED_MUTATION, type ChatSessionChangedMutation } from "@/services/crossTabEvents";

/** Every mutation kind that changes the message tree (graph), i.e. all but title-updated. */
export const GRAPH_MUTATION_KINDS = [
  CHAT_SESSION_CHANGED_MUTATION.SAVED,
  CHAT_SESSION_CHANGED_MUTATION.MESSAGE_DELETED,
  CHAT_SESSION_CHANGED_MUTATION.IMPORTED,
] as const satisfies readonly ChatSessionChangedMutation[];

export const TITLE_MUTATION_KIND = CHAT_SESSION_CHANGED_MUTATION.TITLE_UPDATED;

/** Closed vocabulary for what happens to the revision baton on a given event/outcome. */
export const REVISION_BATON_OUTCOME_KINDS = [
  "unknown-then-recovered-by-accepted-apply",
  "unchanged-non-effect",
] as const;

export type RevisionBatonOutcomeKind = (typeof REVISION_BATON_OUTCOME_KINDS)[number];

/** Closed vocabulary for the persisted mutation gate state after an event. */
export const MUTATION_GATE_OUTCOME_KINDS = ["closed-until-accepted-apply", "unaffected"] as const;

export type MutationGateOutcomeKind = (typeof MUTATION_GATE_OUTCOME_KINDS)[number];

/** Closed vocabulary for what a case does to the in-flight or next mutation retry. */
export const RETRY_OUTCOME_KINDS = ["no-auto-retry-preserve-local-state", "not-applicable"] as const;

export type RetryOutcomeKind = (typeof RETRY_OUTCOME_KINDS)[number];

/** Closed vocabulary for the source event/trigger a row characterizes. */
export const REVISION_FRESHNESS_TRIGGER_KINDS = [
  "graph-hint-received",
  "title-hint-received",
  "conflict-409",
  "canonical-recovery-pending",
  "accepted-apply-success",
  "accepted-apply-failure",
  "accepted-apply-stale-completion",
  "accepted-apply-unsafe-local-state",
] as const;

export type RevisionFreshnessTriggerKind = (typeof REVISION_FRESHNESS_TRIGGER_KINDS)[number];

export interface RevisionFreshnessRow {
  readonly rowSlug: string;
  readonly trigger: RevisionFreshnessTriggerKind;
  readonly mutationKind: ChatSessionChangedMutation | "not-applicable";
  readonly revisionBatonOutcome: RevisionBatonOutcomeKind;
  readonly mutationGateOutcome: MutationGateOutcomeKind;
  readonly retryOutcome: RetryOutcomeKind;
  readonly presentationHandoff: "sent-to-g5-pending-safety-gate" | "not-applicable";
  readonly description: string;
}

const graphHintRows: readonly RevisionFreshnessRow[] = GRAPH_MUTATION_KINDS.map(
  (mutationKind): RevisionFreshnessRow => ({
    rowSlug: `graph-hint-received.${mutationKind}`,
    trigger: "graph-hint-received",
    mutationKind,
    revisionBatonOutcome: "unknown-then-recovered-by-accepted-apply",
    mutationGateOutcome: "closed-until-accepted-apply",
    retryOutcome: "not-applicable",
    presentationHandoff: "sent-to-g5-pending-safety-gate",
    description: `Receiving a ${mutationKind} cross-tab hint unknowns the session revision in the same event turn (the event payload is never adopted as the new revision) and closes the persisted mutation gate until a settled runtime history accepted apply commits a new revision.`,
  }),
);

/**
 * Stable-ID result table: every event/trigger this contract governs, and the
 * revision/gate/retry/presentation-handoff outcome it fixes. This is the
 * independent oracle the production implementation uses.
 */
export const REVISION_FRESHNESS_ROWS: readonly RevisionFreshnessRow[] = [
  ...graphHintRows,
  {
    rowSlug: "title-hint-received",
    trigger: "title-hint-received",
    mutationKind: TITLE_MUTATION_KIND,
    revisionBatonOutcome: "unknown-then-recovered-by-accepted-apply",
    mutationGateOutcome: "closed-until-accepted-apply",
    retryOutcome: "not-applicable",
    presentationHandoff: "sent-to-g5-pending-safety-gate",
    description:
      "A title-updated hint also unknowns the session revision and closes the gate, even though it only triggers the display-facing session list/meta invalidation (invalidateSessionDisplay). The metadata response, session-list row, event payload, and comparison probe are never adopted as the revision baton; only a settled runtime history accepted apply recovers it. If the recovered runtime history is identity-equal to the current visible tree (title-only projection), the accepted apply commits revision/gate without touching branch/scroll/indicator; if it differs, the graph safety/pending contract applies instead.",
  },
  {
    rowSlug: "conflict-409",
    trigger: "conflict-409",
    mutationKind: "not-applicable",
    revisionBatonOutcome: "unknown-then-recovered-by-accepted-apply",
    mutationGateOutcome: "closed-until-accepted-apply",
    retryOutcome: "no-auto-retry-preserve-local-state",
    presentationHandoff: "sent-to-g5-pending-safety-gate",
    description:
      "A 409 response unknowns the revision, closes the persisted mutation gate, and starts a targeted canonical recovery, all as one result. The rejected mutation is never auto-retried; local dirty/partial/optimistic state is preserved so the user can retry after recovery.",
  },
  {
    rowSlug: "canonical-recovery-pending",
    trigger: "canonical-recovery-pending",
    mutationKind: "not-applicable",
    revisionBatonOutcome: "unknown-then-recovered-by-accepted-apply",
    mutationGateOutcome: "closed-until-accepted-apply",
    retryOutcome: "no-auto-retry-preserve-local-state",
    presentationHandoff: "sent-to-g5-pending-safety-gate",
    description:
      "While canonical recovery is in flight (after a hint or a 409), the gate stays closed and the revision stays unknown; new persisted mutations do not bypass this window.",
  },
  {
    rowSlug: "accepted-apply-success",
    trigger: "accepted-apply-success",
    mutationKind: "not-applicable",
    revisionBatonOutcome: "unknown-then-recovered-by-accepted-apply",
    mutationGateOutcome: "unaffected",
    retryOutcome: "not-applicable",
    presentationHandoff: "not-applicable",
    description:
      "A settled runtime history accepted apply commits tree, active selection, and the revision baton together in one transaction, and only this success reopens the persisted mutation gate.",
  },
  {
    rowSlug: "accepted-apply-failure",
    trigger: "accepted-apply-failure",
    mutationKind: "not-applicable",
    revisionBatonOutcome: "unchanged-non-effect",
    mutationGateOutcome: "closed-until-accepted-apply",
    retryOutcome: "not-applicable",
    presentationHandoff: "not-applicable",
    description: "An apply failure leaves the revision unknown and the gate closed; the gate does not open on failure.",
  },
  {
    rowSlug: "accepted-apply-stale-completion",
    trigger: "accepted-apply-stale-completion",
    mutationKind: "not-applicable",
    revisionBatonOutcome: "unchanged-non-effect",
    mutationGateOutcome: "closed-until-accepted-apply",
    retryOutcome: "not-applicable",
    presentationHandoff: "not-applicable",
    description:
      "A stale completion (an apply that resolves after a newer recovery has already superseded it) is a non-effect on the revision baton and does not open the gate.",
  },
  {
    rowSlug: "accepted-apply-unsafe-local-state",
    trigger: "accepted-apply-unsafe-local-state",
    mutationKind: "not-applicable",
    revisionBatonOutcome: "unchanged-non-effect",
    mutationGateOutcome: "closed-until-accepted-apply",
    retryOutcome: "not-applicable",
    presentationHandoff: "sent-to-g5-pending-safety-gate",
    description:
      "When the local state is unsafe for visible apply (per the presentation safety gate), the gate does not open; the recovered snapshot is sent to pending instead of committing.",
  },
];
