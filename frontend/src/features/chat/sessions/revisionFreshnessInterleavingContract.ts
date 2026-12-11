/**
 * Independent contract fixture for revision freshness and pending handoff,
 * continued from `revisionFreshnessContract.ts`.
 *
 * This module fixes the graph/title interleaving table (lost/reordered hints
 * and recoveries across the same session recovery epoch), the title-only
 * equivalence shortcut, and the Stage 2 non-effect surface table. Split from
 * the main result table by responsibility, not by an arbitrary line count.
 */

import type { MutationGateOutcomeKind, RetryOutcomeKind, RevisionBatonOutcomeKind } from "./revisionFreshnessContract";

/** Closed vocabulary for the graph/title interleaving cases in `GRAPH_TITLE_INTERLEAVING_ROWS`. */
export const INTERLEAVING_CASE_KINDS = [
  "graph-hint-lost-then-title-hint",
  "graph-then-title",
  "title-then-graph",
  "both-recoveries-reversed-order",
  "mutation-during-recovery",
] as const;

export type InterleavingCaseKind = (typeof INTERLEAVING_CASE_KINDS)[number];

export interface GraphTitleInterleavingRow {
  readonly rowSlug: string;
  readonly caseKind: InterleavingCaseKind;
  readonly treeIdentityOutcome: "settled-runtime-history-only" | "unchanged-until-settled-runtime-history";
  readonly settlementGenerationOutcome: "advances-only-on-accepted-apply";
  readonly revisionBatonOutcome: RevisionBatonOutcomeKind;
  readonly mutationGateOutcome: MutationGateOutcomeKind;
  readonly presentationHandoff: "sent-to-g5-pending-safety-gate";
  readonly retryOutcome: RetryOutcomeKind;
  readonly description: string;
}

/**
 * Stable-ID interleaving table: graph and title hints/recoveries can be lost
 * or arrive out of order across the same session recovery epoch. Every row
 * fixes that no old tree ever gets committed together with a new revision.
 */
export const GRAPH_TITLE_INTERLEAVING_ROWS: readonly GraphTitleInterleavingRow[] = [
  {
    rowSlug: "graph-hint-lost-then-title-hint",
    caseKind: "graph-hint-lost-then-title-hint",
    treeIdentityOutcome: "unchanged-until-settled-runtime-history",
    settlementGenerationOutcome: "advances-only-on-accepted-apply",
    revisionBatonOutcome: "unknown-then-recovered-by-accepted-apply",
    mutationGateOutcome: "closed-until-accepted-apply",
    presentationHandoff: "sent-to-g5-pending-safety-gate",
    retryOutcome: "no-auto-retry-preserve-local-state",
    description:
      "A lost graph hint followed by a received title hint stays in the same session recovery epoch: the title hint's recovery must fetch settled runtime history and cannot commit a new revision on top of the stale tree left by the missed graph change.",
  },
  {
    rowSlug: "graph-then-title",
    caseKind: "graph-then-title",
    treeIdentityOutcome: "settled-runtime-history-only",
    settlementGenerationOutcome: "advances-only-on-accepted-apply",
    revisionBatonOutcome: "unknown-then-recovered-by-accepted-apply",
    mutationGateOutcome: "closed-until-accepted-apply",
    presentationHandoff: "sent-to-g5-pending-safety-gate",
    retryOutcome: "no-auto-retry-preserve-local-state",
    description:
      "A graph hint followed by a title hint keeps the gate closed across both; only the later settled runtime history accepted apply (covering both changes) commits tree and revision together.",
  },
  {
    rowSlug: "title-then-graph",
    caseKind: "title-then-graph",
    treeIdentityOutcome: "settled-runtime-history-only",
    settlementGenerationOutcome: "advances-only-on-accepted-apply",
    revisionBatonOutcome: "unknown-then-recovered-by-accepted-apply",
    mutationGateOutcome: "closed-until-accepted-apply",
    presentationHandoff: "sent-to-g5-pending-safety-gate",
    retryOutcome: "no-auto-retry-preserve-local-state",
    description:
      "A title hint followed by a graph hint also keeps the gate closed across both changes; the title-only equivalence shortcut never applies here because a graph difference has been signaled before the accepted apply.",
  },
  {
    rowSlug: "both-recoveries-reversed-order",
    caseKind: "both-recoveries-reversed-order",
    treeIdentityOutcome: "settled-runtime-history-only",
    settlementGenerationOutcome: "advances-only-on-accepted-apply",
    revisionBatonOutcome: "unknown-then-recovered-by-accepted-apply",
    mutationGateOutcome: "closed-until-accepted-apply",
    presentationHandoff: "sent-to-g5-pending-safety-gate",
    retryOutcome: "no-auto-retry-preserve-local-state",
    description:
      "When the title recovery response arrives after the graph recovery response (reversed from hint-arrival order), the gate still stays closed until the settled runtime history accepted apply that covers the latest known state commits; an earlier-arriving response never commits a revision alone.",
  },
  {
    rowSlug: "mutation-during-recovery",
    caseKind: "mutation-during-recovery",
    treeIdentityOutcome: "unchanged-until-settled-runtime-history",
    settlementGenerationOutcome: "advances-only-on-accepted-apply",
    revisionBatonOutcome: "unknown-then-recovered-by-accepted-apply",
    mutationGateOutcome: "closed-until-accepted-apply",
    presentationHandoff: "sent-to-g5-pending-safety-gate",
    retryOutcome: "no-auto-retry-preserve-local-state",
    description:
      "A persisted mutation attempted while a graph/title recovery epoch is open is rejected by the closed gate rather than racing the recovery; it is not auto-retried and local state is preserved for the user to retry after the epoch's accepted apply.",
  },
];

/**
 * Title-only equivalence shortcut: fixes the exact condition under which a
 * title hint's accepted apply may skip branch/scroll/indicator changes.
 */
export interface TitleOnlyEquivalenceContract {
  readonly requiresGraphIdentityEqual: true;
  readonly requiresSelectionIdentityEqual: true;
  readonly requiresSettlementGenerationEqual: true;
  readonly onEquivalence: "commit-revision-and-open-gate-only";
  readonly onGraphDifference: "route-to-graph-safety-pending-contract";
}

export const TITLE_ONLY_EQUIVALENCE_CONTRACT: TitleOnlyEquivalenceContract = {
  requiresGraphIdentityEqual: true,
  requiresSelectionIdentityEqual: true,
  requiresSettlementGenerationEqual: true,
  onEquivalence: "commit-revision-and-open-gate-only",
  onGraphDifference: "route-to-graph-safety-pending-contract",
};

/** Closed set of surfaces this contract fixes as non-effect except through an accepted apply. */
export const REVISION_FRESHNESS_NON_EFFECT_SURFACES = [
  "visible-tree",
  "active-selection",
  "stream-buffer",
  "dirty-optimistic-state",
  "revision-baton",
  "persisted-mutation-gate",
  "auto-retry-of-rejected-mutation",
] as const;

export type RevisionFreshnessNonEffectSurface = (typeof REVISION_FRESHNESS_NON_EFFECT_SURFACES)[number];

export interface NonEffectRow {
  readonly surface: RevisionFreshnessNonEffectSurface;
  readonly nonEffectUntil: "settled-runtime-history-accepted-apply";
  readonly description: string;
}

/**
 * Stage 2 side-effect surface table: every one of these surfaces is fixed as
 * non-effect for every trigger in `REVISION_FRESHNESS_ROWS` and
 * `GRAPH_TITLE_INTERLEAVING_ROWS` except a successful settled runtime
 * history accepted apply, which commits all of them together in one
 * transaction.
 */
export const REVISION_FRESHNESS_NON_EFFECT_ROWS: readonly NonEffectRow[] = REVISION_FRESHNESS_NON_EFFECT_SURFACES.map(
  (surface): NonEffectRow => ({
    surface,
    nonEffectUntil: "settled-runtime-history-accepted-apply",
    description: `${surface} is unchanged by any hint, 409, or pending-recovery event; only a settled runtime history accepted apply may change it, and it does so together with every other surface in this table in the same transaction.`,
  }),
);
