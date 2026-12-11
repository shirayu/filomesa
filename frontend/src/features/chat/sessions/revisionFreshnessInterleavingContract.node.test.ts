import { describe, expect, it } from "vitest";
import {
  GRAPH_TITLE_INTERLEAVING_ROWS,
  INTERLEAVING_CASE_KINDS,
  REVISION_FRESHNESS_NON_EFFECT_ROWS,
  REVISION_FRESHNESS_NON_EFFECT_SURFACES,
  TITLE_ONLY_EQUIVALENCE_CONTRACT,
} from "./revisionFreshnessInterleavingContract";

describe("revision freshness interleaving and non-effect contract fixture", () => {
  it("fixes exactly the five documented interleaving cases with unique slugs", () => {
    expect(GRAPH_TITLE_INTERLEAVING_ROWS).toHaveLength(5);
    const caseKinds = GRAPH_TITLE_INTERLEAVING_ROWS.map((row) => row.caseKind);
    expect(new Set(caseKinds)).toEqual(new Set(INTERLEAVING_CASE_KINDS));
    const rowSlugs = GRAPH_TITLE_INTERLEAVING_ROWS.map((row) => row.rowSlug);
    expect(new Set(rowSlugs).size).toBe(rowSlugs.length);
  });

  it("never commits a new revision onto an old tree in any interleaving row", () => {
    for (const row of GRAPH_TITLE_INTERLEAVING_ROWS) {
      expect(row.revisionBatonOutcome).toBe("unknown-then-recovered-by-accepted-apply");
      expect(row.mutationGateOutcome).toBe("closed-until-accepted-apply");
      expect(row.settlementGenerationOutcome).toBe("advances-only-on-accepted-apply");
      expect(["settled-runtime-history-only", "unchanged-until-settled-runtime-history"]).toContain(
        row.treeIdentityOutcome,
      );
    }
  });

  it("routes every interleaving row's recovered snapshot to the G5 pending safety gate", () => {
    for (const row of GRAPH_TITLE_INTERLEAVING_ROWS) {
      expect(row.presentationHandoff).toBe("sent-to-g5-pending-safety-gate");
    }
  });

  it("fixes the title-only equivalence shortcut as revision/gate-only unless a graph difference exists", () => {
    expect(TITLE_ONLY_EQUIVALENCE_CONTRACT).toEqual({
      requiresGraphIdentityEqual: true,
      requiresSelectionIdentityEqual: true,
      requiresSettlementGenerationEqual: true,
      onEquivalence: "commit-revision-and-open-gate-only",
      onGraphDifference: "route-to-graph-safety-pending-contract",
    });
  });

  it("fixes exactly seven non-effect surfaces with one row per surface", () => {
    expect(REVISION_FRESHNESS_NON_EFFECT_SURFACES).toEqual([
      "visible-tree",
      "active-selection",
      "stream-buffer",
      "dirty-optimistic-state",
      "revision-baton",
      "persisted-mutation-gate",
      "auto-retry-of-rejected-mutation",
    ]);
    expect(REVISION_FRESHNESS_NON_EFFECT_ROWS).toHaveLength(REVISION_FRESHNESS_NON_EFFECT_SURFACES.length);
    const surfaces = REVISION_FRESHNESS_NON_EFFECT_ROWS.map((row) => row.surface);
    expect(new Set(surfaces)).toEqual(new Set(REVISION_FRESHNESS_NON_EFFECT_SURFACES));
  });

  it("fixes every non-effect surface as changeable only by a settled runtime history accepted apply", () => {
    for (const row of REVISION_FRESHNESS_NON_EFFECT_ROWS) {
      expect(row.nonEffectUntil).toBe("settled-runtime-history-accepted-apply");
    }
  });
});
