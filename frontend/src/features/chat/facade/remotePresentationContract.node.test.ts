import { describe, expect, it } from "vitest";
import {
  compareAcceptedRemotePresentationIdentity,
  isAcceptedRemotePresentationTitleOnlyEquivalent,
  isAllowedRemotePresentationTransition,
  isRemotePresentationExpectationCase,
  isRemotePresentationPendingProvenance,
  isRemotePresentationProvenance,
  REMOTE_PRESENTATION_EXPECTATION_CASES,
  REMOTE_PRESENTATION_EXPECTATION_CONSUMER_KINDS,
  REMOTE_PRESENTATION_EXPECTATION_INPUT_KINDS,
  REMOTE_PRESENTATION_EXPECTATION_SLUGS,
  REMOTE_PRESENTATION_EXPECTED_ACTION_KINDS,
  REMOTE_PRESENTATION_GRAPH_SHAPE_KINDS,
  REMOTE_PRESENTATION_OUTCOME_KINDS,
  REMOTE_PRESENTATION_PROVENANCE,
  REMOTE_PRESENTATION_PROVENANCE_KINDS,
  REMOTE_PRESENTATION_SAFE_CASES,
  REMOTE_PRESENTATION_SNAPSHOT_KINDS,
  REMOTE_PRESENTATION_STATE_CONTRACT,
  REMOTE_PRESENTATION_TRANSITION_CASES,
  REMOTE_PRESENTATION_TRANSITION_KINDS,
  REMOTE_PRESENTATION_UNSAFE_CASES,
  REMOTE_PRESENTATION_UNSAFE_REASON_KINDS,
} from "./remotePresentationContract";
import { REMOTE_PRESENTATION_IDENTITY_FIXTURE } from "./remotePresentationIdentityFixture";

describe("remote presentation contract fixture", () => {
  it("fixes the closed provenance vocabulary and rejects unknown runtime values", () => {
    expect(REMOTE_PRESENTATION_PROVENANCE_KINDS).toEqual(["local-proven", "unknown", "accepted-apply", "initial"]);
    expect(new Set(REMOTE_PRESENTATION_PROVENANCE_KINDS).size).toBe(REMOTE_PRESENTATION_PROVENANCE_KINDS.length);
    for (const provenance of REMOTE_PRESENTATION_PROVENANCE_KINDS) {
      expect(isRemotePresentationProvenance(REMOTE_PRESENTATION_PROVENANCE[provenance])).toBe(true);
    }
    expect(isRemotePresentationProvenance("remote-event")).toBe(false);
    expect(isRemotePresentationProvenance(undefined)).toBe(false);
    expect(isRemotePresentationPendingProvenance(REMOTE_PRESENTATION_PROVENANCE.unknown)).toBe(true);
    expect(isRemotePresentationPendingProvenance(REMOTE_PRESENTATION_PROVENANCE["local-proven"])).toBe(true);
    expect(isRemotePresentationPendingProvenance("unknown")).toBe(true);
  });

  it("keeps the independent expectation fixture closed and mutation-sensitive", () => {
    const expectedCases = [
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
    ] as const;

    expect(REMOTE_PRESENTATION_EXPECTATION_SLUGS).toEqual(expectedCases.map(({ expectationSlug }) => expectationSlug));
    expect(REMOTE_PRESENTATION_EXPECTATION_CASES).toEqual(expectedCases);
    expect(new Set(REMOTE_PRESENTATION_EXPECTATION_CASES.map(({ expectationSlug }) => expectationSlug)).size).toBe(4);
    expect(REMOTE_PRESENTATION_EXPECTATION_INPUT_KINDS).toEqual([
      "initial-hydration",
      "identity-preserving-descendant-append",
      "unsafe-context",
      "pending-snapshot",
    ]);
    expect(REMOTE_PRESENTATION_EXPECTED_ACTION_KINDS).toEqual(["auto-apply", "pending", "explicit-apply"]);
    expect(REMOTE_PRESENTATION_EXPECTATION_CONSUMER_KINDS).toEqual([
      "session-history-apply",
      "pending-presentation-gate",
      "accepted-presentation-apply",
    ]);
    for (const expectationCase of REMOTE_PRESENTATION_EXPECTATION_CASES) {
      expect(isRemotePresentationExpectationCase(expectationCase)).toBe(true);
    }

    const mutationDimensions = [
      ["expectationSlug", "unknown-case"],
      ["input", "unknown-input"],
      ["transition", "unknown-transition"],
      ["expectedAction", "unknown-action"],
      ["provenance", "unknown-provenance"],
      ["owner", "unknown-owner"],
      ["consumer", "unknown-consumer"],
    ] as const;
    for (const [field, value] of mutationDimensions) {
      const mutated = { ...REMOTE_PRESENTATION_EXPECTATION_CASES[0], [field]: value };
      expect(isRemotePresentationExpectationCase(mutated)).toBe(false);
    }
  });

  it("keeps the state transition oracle closed, unique, and independently addressable", () => {
    const expectedTransitions = [
      ["session-switch", "initial", "initial"],
      ["local-reconciliation", "following", "local-proven"],
      ["remote-event-reconciliation", "following", "unknown"],
      ["remote-event-pending", "pending", "unknown"],
      ["local-partial-pending", "pending", "local-proven"],
      ["accepted-apply", "following", "accepted-apply"],
      ["user-branch-selection", "detached", "local-proven"],
      ["scroll-detach", "detached", "local-proven"],
    ] as const;
    expect(REMOTE_PRESENTATION_TRANSITION_KINDS).toEqual(expectedTransitions.map(([transition]) => transition));
    expect(REMOTE_PRESENTATION_TRANSITION_CASES).toHaveLength(expectedTransitions.length);
    expect(new Set(REMOTE_PRESENTATION_TRANSITION_CASES.map(({ transition }) => transition)).size).toBe(
      expectedTransitions.length,
    );

    for (const [index, [transition, to, provenance]] of expectedTransitions.entries()) {
      const row = REMOTE_PRESENTATION_TRANSITION_CASES[index];
      expect(row).toMatchObject({ transition, to, provenance: REMOTE_PRESENTATION_PROVENANCE[provenance] });
      expect(row.from.length).toBeGreaterThan(0);
      for (const from of row.from) {
        expect(isAllowedRemotePresentationTransition(from, transition, to, row.provenance)).toBe(true);
      }
      expect(
        isAllowedRemotePresentationTransition(
          row.from[0],
          transition,
          to,
          REMOTE_PRESENTATION_PROVENANCE["local-proven"],
        ),
      ).toBe(provenance === "local-proven");
    }
    expect(REMOTE_PRESENTATION_TRANSITION_CASES.find((row) => row.transition === "local-partial-pending")).toEqual({
      transition: "local-partial-pending",
      from: ["following", "detached", "pending"],
      to: "pending",
      provenance: REMOTE_PRESENTATION_PROVENANCE["local-proven"],
      owner: "pending-presentation",
    });
    expect(
      isAllowedRemotePresentationTransition(
        "initial",
        "accepted-apply",
        "following",
        REMOTE_PRESENTATION_PROVENANCE["accepted-apply"],
      ),
    ).toBe(false);
  });

  it("fixes exactly the documented unsafe preconditions with stable keys", () => {
    expect(REMOTE_PRESENTATION_UNSAFE_REASON_KINDS).toEqual([
      "in-flight-stream",
      "in-flight-persisted-mutation",
      "dirty-optimistic",
      "message-edit-draft",
      "just-finished-awaiting-reconciliation",
    ]);
    expect(new Set(REMOTE_PRESENTATION_UNSAFE_REASON_KINDS).size).toBe(REMOTE_PRESENTATION_UNSAFE_REASON_KINDS.length);
  });

  it("forces the same non-effect pending outcome for every unsafe case", () => {
    expect(REMOTE_PRESENTATION_UNSAFE_CASES).toHaveLength(5);
    for (const unsafeCase of REMOTE_PRESENTATION_UNSAFE_CASES) {
      expect(unsafeCase.outcome).toBe("unsafe-non-effect-pending");
      expect(unsafeCase.caseSlug).toBe(`unsafe.${unsafeCase.unsafeReasonKind}`);
    }
    const caseSlugs = REMOTE_PRESENTATION_UNSAFE_CASES.map((unsafeCase) => unsafeCase.caseSlug);
    expect(new Set(caseSlugs).size).toBe(caseSlugs.length);
  });

  it("fixes exactly the closed graph/scroll combinations", () => {
    expect(REMOTE_PRESENTATION_GRAPH_SHAPE_KINDS).toEqual([
      "initial-hydration",
      "identity-preserving-descendant-append",
      "other",
    ]);
    expect(REMOTE_PRESENTATION_SAFE_CASES).toHaveLength(6);
    const combinations = new Set(
      REMOTE_PRESENTATION_SAFE_CASES.map((row) => `${row.graphShape}:${row.scrollFollowing}`),
    );
    expect(combinations).toEqual(
      new Set(
        REMOTE_PRESENTATION_GRAPH_SHAPE_KINDS.flatMap((graphShape) => [`${graphShape}:true`, `${graphShape}:false`]),
      ),
    );
    const caseSlugs = REMOTE_PRESENTATION_SAFE_CASES.map((row) => row.caseSlug);
    expect(new Set(caseSlugs).size).toBe(caseSlugs.length);
  });

  it("applies immediately only for initial hydration or descendant append while following", () => {
    const immediateRows = REMOTE_PRESENTATION_SAFE_CASES.filter(
      (row) => row.outcome === "immediate-apply-no-indicator",
    );
    expect(immediateRows.map(({ graphShape, scrollFollowing }) => ({ graphShape, scrollFollowing }))).toEqual([
      { graphShape: "initial-hydration", scrollFollowing: true },
      { graphShape: "identity-preserving-descendant-append", scrollFollowing: true },
    ]);
    const pendingRows = REMOTE_PRESENTATION_SAFE_CASES.filter((row) => row.outcome === "pending-with-apply-affordance");
    expect(pendingRows).toHaveLength(4);
  });

  it("uses only the closed outcome vocabulary across safe and unsafe rows", () => {
    const usedOutcomes = new Set([
      ...REMOTE_PRESENTATION_SAFE_CASES.map((row) => row.outcome),
      ...REMOTE_PRESENTATION_UNSAFE_CASES.map((row) => row.outcome),
    ]);
    for (const outcome of usedOutcomes) {
      expect(REMOTE_PRESENTATION_OUTCOME_KINDS).toContain(outcome);
    }
  });

  it("keeps presentation state tab-local, non-persistent, and out of the cross-tab event source", () => {
    expect(REMOTE_PRESENTATION_STATE_CONTRACT).toEqual({
      tabLocal: true,
      persisted: false,
      crossTabEventSource: false,
      indicatorSourceOfTruth: "settled-snapshot-comparison",
    });
  });

  it("keeps canonical, visible, and pending settled snapshots as distinct identities", () => {
    expect(REMOTE_PRESENTATION_SNAPSHOT_KINDS).toEqual([
      "canonical-query-snapshot",
      "visible-snapshot",
      "pending-settled-snapshot",
    ]);
    expect(new Set(REMOTE_PRESENTATION_SNAPSHOT_KINDS).size).toBe(REMOTE_PRESENTATION_SNAPSHOT_KINDS.length);
  });

  it("uses the independent literal identity matrix as a fail-closed oracle", () => {
    expect(REMOTE_PRESENTATION_IDENTITY_FIXTURE.map(({ caseSlug }) => caseSlug)).toEqual([
      "present.present",
      "missing.missing",
      "present.mismatch",
      "older",
      "newer",
    ]);

    for (const fixtureCase of REMOTE_PRESENTATION_IDENTITY_FIXTURE) {
      expect(compareAcceptedRemotePresentationIdentity(fixtureCase.candidate, fixtureCase.expected)).toBe(
        fixtureCase.outcome,
      );
      expect(isAcceptedRemotePresentationTitleOnlyEquivalent(fixtureCase.candidate, fixtureCase.expected)).toBe(
        fixtureCase.titleOnlyEquivalent,
      );
    }
  });

  it("requires selection to be part of the settled identity", () => {
    const present = REMOTE_PRESENTATION_IDENTITY_FIXTURE.find(({ caseSlug }) => caseSlug === "present.present");
    const mismatch = REMOTE_PRESENTATION_IDENTITY_FIXTURE.find(({ caseSlug }) => caseSlug === "present.mismatch");
    expect(present?.candidate).toHaveProperty("selection");
    expect(present?.candidate).not.toHaveProperty("latestLeaf");
    expect(mismatch?.outcome).toBe("contract-conflict");
  });

  it("never accepts absent settlement generation, including missing/missing", () => {
    const missing = REMOTE_PRESENTATION_IDENTITY_FIXTURE.find(({ caseSlug }) => caseSlug === "missing.missing");
    expect(missing).toBeDefined();
    expect(compareAcceptedRemotePresentationIdentity(missing!.candidate, missing!.expected)).not.toBe("accepted");
  });
});
