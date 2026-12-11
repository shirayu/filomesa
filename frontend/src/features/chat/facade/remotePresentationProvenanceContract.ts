import { PRESENTATION_ORIGIN_KIND } from "@/types/api/contracts.gen";

/**
 * Independent contract fixture for the remote presentation state contract.
 *
 * This module is the independent oracle for presentation-state provenance,
 * the state transition table, and the four expectation cases. It does not
 * implement the gate; production caller behavior and source-identity wiring
 * are owned by the downstream implementation, not by this
 * contract fixture.
 *
 * Three of the four provenance kinds below (`local-proven`, `unknown`, `initial`) are the
 * Python/generated `PresentationOriginKind` closed vocabulary (see
 * `presentationOriginContract.ts`): they describe *why the data changed*, produced only by the
 * origin classifier from the backend action cause and the tab-local action ledger. The fourth,
 * `accepted-apply`, is not an origin value; it is the write-authority provenance recorded only
 * when this tab's own accepted apply commits the visible tree, and must never be produced by the
 * origin classifier.
 */

/** Frontend-only write-authority provenance; origin values come from the generated backend contract. */
const ACCEPTED_APPLY_PROVENANCE = "accepted-apply" as const;

/** Closed provenance vocabulary for presentation-state writers. */
export const REMOTE_PRESENTATION_PROVENANCE_KINDS = [
  PRESENTATION_ORIGIN_KIND.LOCAL_PROVEN,
  PRESENTATION_ORIGIN_KIND.UNKNOWN,
  ACCEPTED_APPLY_PROVENANCE,
  PRESENTATION_ORIGIN_KIND.INITIAL,
] as const;

export type RemotePresentationProvenanceKind = (typeof REMOTE_PRESENTATION_PROVENANCE_KINDS)[number];

/** Closed provenance type: every writer must supply one of the vocabulary kinds. */
export type RemotePresentationProvenance = RemotePresentationProvenanceKind;

/** Runtime values used by every production provenance writer. */
export const REMOTE_PRESENTATION_PROVENANCE = {
  [PRESENTATION_ORIGIN_KIND.LOCAL_PROVEN]: PRESENTATION_ORIGIN_KIND.LOCAL_PROVEN,
  [PRESENTATION_ORIGIN_KIND.UNKNOWN]: PRESENTATION_ORIGIN_KIND.UNKNOWN,
  [ACCEPTED_APPLY_PROVENANCE]: ACCEPTED_APPLY_PROVENANCE,
  [PRESENTATION_ORIGIN_KIND.INITIAL]: PRESENTATION_ORIGIN_KIND.INITIAL,
} as const satisfies Record<RemotePresentationProvenanceKind, RemotePresentationProvenance>;

export const isRemotePresentationProvenance = (value: unknown): value is RemotePresentationProvenance =>
  typeof value === "string" && (REMOTE_PRESENTATION_PROVENANCE_KINDS as readonly string[]).includes(value);

/** Retained local partials and unproven/initial origins may create a pending snapshot. */
const REMOTE_PRESENTATION_PENDING_PROVENANCE_KINDS = [
  PRESENTATION_ORIGIN_KIND.LOCAL_PROVEN,
  PRESENTATION_ORIGIN_KIND.UNKNOWN,
  PRESENTATION_ORIGIN_KIND.INITIAL,
] as const;
export type RemotePresentationPendingProvenance = Exclude<
  RemotePresentationProvenanceKind,
  typeof ACCEPTED_APPLY_PROVENANCE
>;

export const isRemotePresentationPendingProvenance = (value: unknown): value is RemotePresentationPendingProvenance =>
  isRemotePresentationProvenance(value) &&
  (REMOTE_PRESENTATION_PENDING_PROVENANCE_KINDS as readonly string[]).includes(value);

const REMOTE_PRESENTATION_CONTEXT_KINDS = ["initial", "following", "detached", "pending"] as const;
export type RemotePresentationContextKind = (typeof REMOTE_PRESENTATION_CONTEXT_KINDS)[number];

export const REMOTE_PRESENTATION_TRANSITION_KINDS = [
  "session-switch",
  "local-reconciliation",
  "remote-event-reconciliation",
  "remote-event-pending",
  "local-partial-pending",
  "accepted-apply",
  "user-branch-selection",
  "scroll-detach",
] as const;
export type RemotePresentationTransitionKind = (typeof REMOTE_PRESENTATION_TRANSITION_KINDS)[number];

export const REMOTE_PRESENTATION_OWNER_KINDS = [
  "session-history",
  "pending-presentation",
  "session-lifecycle",
  "chat-interaction",
] as const;
export type RemotePresentationOwnerKind = (typeof REMOTE_PRESENTATION_OWNER_KINDS)[number];

export interface RemotePresentationTransitionCase {
  readonly transition: RemotePresentationTransitionKind;
  readonly from: readonly RemotePresentationContextKind[];
  readonly to: RemotePresentationContextKind;
  readonly provenance: RemotePresentationProvenance;
  readonly owner: RemotePresentationOwnerKind;
}

/**
 * Independent state/provenance handoff table. This is deliberately literal:
 * it is the contract oracle, not a projection of the reducer or hook.
 */
export const REMOTE_PRESENTATION_TRANSITION_CASES: readonly RemotePresentationTransitionCase[] = [
  {
    transition: "session-switch",
    from: ["initial", "following", "detached", "pending"],
    to: "initial",
    provenance: REMOTE_PRESENTATION_PROVENANCE.initial,
    owner: "session-history",
  },
  {
    transition: "local-reconciliation",
    from: ["initial", "following", "detached"],
    to: "following",
    provenance: REMOTE_PRESENTATION_PROVENANCE["local-proven"],
    owner: "session-history",
  },
  {
    transition: "remote-event-reconciliation",
    from: ["following"],
    to: "following",
    provenance: REMOTE_PRESENTATION_PROVENANCE.unknown,
    owner: "session-history",
  },
  {
    transition: "remote-event-pending",
    from: ["following", "detached"],
    to: "pending",
    provenance: REMOTE_PRESENTATION_PROVENANCE.unknown,
    owner: "pending-presentation",
  },
  {
    transition: "local-partial-pending",
    from: ["following", "detached", "pending"],
    to: "pending",
    provenance: REMOTE_PRESENTATION_PROVENANCE["local-proven"],
    owner: "pending-presentation",
  },
  {
    transition: "accepted-apply",
    from: ["pending"],
    to: "following",
    provenance: REMOTE_PRESENTATION_PROVENANCE["accepted-apply"],
    owner: "session-lifecycle",
  },
  {
    transition: "user-branch-selection",
    from: ["following", "pending"],
    to: "detached",
    provenance: REMOTE_PRESENTATION_PROVENANCE["local-proven"],
    owner: "chat-interaction",
  },
  {
    transition: "scroll-detach",
    from: ["following"],
    to: "detached",
    provenance: REMOTE_PRESENTATION_PROVENANCE["local-proven"],
    owner: "chat-interaction",
  },
];

export const isAllowedRemotePresentationTransition = (
  from: RemotePresentationContextKind,
  transition: RemotePresentationTransitionKind,
  to: RemotePresentationContextKind,
  provenance: RemotePresentationProvenance,
): boolean =>
  REMOTE_PRESENTATION_TRANSITION_CASES.some(
    (row) => row.transition === transition && row.to === to && row.provenance === provenance && row.from.includes(from),
  );

export const REMOTE_PRESENTATION_EXPECTATION_SLUGS = [
  "initial-hydration",
  "descendant-append",
  "unsafe-context",
  "pending-snapshot",
] as const;
export type RemotePresentationExpectationSlug = (typeof REMOTE_PRESENTATION_EXPECTATION_SLUGS)[number];

export const REMOTE_PRESENTATION_EXPECTATION_INPUT_KINDS = [
  "initial-hydration",
  "identity-preserving-descendant-append",
  "unsafe-context",
  "pending-snapshot",
] as const;
export type RemotePresentationExpectationInputKind = (typeof REMOTE_PRESENTATION_EXPECTATION_INPUT_KINDS)[number];

export const REMOTE_PRESENTATION_EXPECTED_ACTION_KINDS = ["auto-apply", "pending", "explicit-apply"] as const;
export type RemotePresentationExpectedAction = (typeof REMOTE_PRESENTATION_EXPECTED_ACTION_KINDS)[number];

export const REMOTE_PRESENTATION_EXPECTATION_CONSUMER_KINDS = [
  "session-history-apply",
  "pending-presentation-gate",
  "accepted-presentation-apply",
] as const;
export type RemotePresentationExpectationConsumer = (typeof REMOTE_PRESENTATION_EXPECTATION_CONSUMER_KINDS)[number];

export interface RemotePresentationExpectationCase {
  readonly expectationSlug: RemotePresentationExpectationSlug;
  readonly input: RemotePresentationExpectationInputKind;
  readonly transition: RemotePresentationTransitionKind;
  readonly expectedAction: RemotePresentationExpectedAction;
  readonly provenance: RemotePresentationProvenance;
  readonly owner: RemotePresentationOwnerKind;
  readonly consumer: RemotePresentationExpectationConsumer;
}

/**
 * Independent expectation fixture. It is intentionally literal and is
 * not derived from transition rows or production gate output. The owner and
 * consumer fields are handoff metadata for the downstream production task;
 * they are not a runtime caller registry.
 */
export const REMOTE_PRESENTATION_EXPECTATION_CASES: readonly RemotePresentationExpectationCase[] = [
  {
    expectationSlug: "initial-hydration",
    input: "initial-hydration",
    transition: "session-switch",
    expectedAction: "auto-apply",
    provenance: REMOTE_PRESENTATION_PROVENANCE.initial,
    owner: "session-history",
    consumer: "session-history-apply",
  },
  {
    expectationSlug: "descendant-append",
    input: "identity-preserving-descendant-append",
    transition: "remote-event-reconciliation",
    expectedAction: "auto-apply",
    provenance: REMOTE_PRESENTATION_PROVENANCE.unknown,
    owner: "session-history",
    consumer: "session-history-apply",
  },
  {
    expectationSlug: "unsafe-context",
    input: "unsafe-context",
    transition: "remote-event-pending",
    expectedAction: "pending",
    provenance: REMOTE_PRESENTATION_PROVENANCE.unknown,
    owner: "pending-presentation",
    consumer: "pending-presentation-gate",
  },
  {
    expectationSlug: "pending-snapshot",
    input: "pending-snapshot",
    transition: "accepted-apply",
    expectedAction: "explicit-apply",
    provenance: REMOTE_PRESENTATION_PROVENANCE["accepted-apply"],
    owner: "session-lifecycle",
    consumer: "accepted-presentation-apply",
  },
];

const isClosedString = (value: unknown, vocabulary: readonly string[]): boolean =>
  typeof value === "string" && vocabulary.includes(value);

/** Runtime shape guard for the independent expectation fixture and its mutations. */
export const isRemotePresentationExpectationCase = (value: unknown): value is RemotePresentationExpectationCase => {
  if (typeof value !== "object" || value === null) {
    return false;
  }
  const candidate = value as Partial<RemotePresentationExpectationCase>;
  return (
    isClosedString(candidate.expectationSlug, REMOTE_PRESENTATION_EXPECTATION_SLUGS) &&
    isClosedString(candidate.input, REMOTE_PRESENTATION_EXPECTATION_INPUT_KINDS) &&
    isClosedString(candidate.transition, REMOTE_PRESENTATION_TRANSITION_KINDS) &&
    isClosedString(candidate.expectedAction, REMOTE_PRESENTATION_EXPECTED_ACTION_KINDS) &&
    isRemotePresentationProvenance(candidate.provenance) &&
    isClosedString(candidate.owner, REMOTE_PRESENTATION_OWNER_KINDS) &&
    isClosedString(candidate.consumer, REMOTE_PRESENTATION_EXPECTATION_CONSUMER_KINDS)
  );
};
