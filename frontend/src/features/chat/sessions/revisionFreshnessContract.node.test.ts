import { describe, expect, it } from "vitest";
import {
  GRAPH_MUTATION_KINDS,
  MUTATION_GATE_OUTCOME_KINDS,
  RETRY_OUTCOME_KINDS,
  REVISION_BATON_OUTCOME_KINDS,
  REVISION_FRESHNESS_ROWS,
  REVISION_FRESHNESS_TRIGGER_KINDS,
  TITLE_MUTATION_KIND,
} from "./revisionFreshnessContract";

describe("revision freshness contract fixture", () => {
  it("fixes exactly the graph mutation kinds as every mutation kind other than title-updated", () => {
    expect(GRAPH_MUTATION_KINDS).toEqual(["saved", "message-deleted", "imported"]);
    expect(GRAPH_MUTATION_KINDS).not.toContain(TITLE_MUTATION_KIND);
    expect(new Set(GRAPH_MUTATION_KINDS).size).toBe(GRAPH_MUTATION_KINDS.length);
  });

  it("has one row per graph mutation kind plus title/409/pending/apply-outcome rows, all with unique slugs", () => {
    expect(REVISION_FRESHNESS_ROWS).toHaveLength(GRAPH_MUTATION_KINDS.length + 7);
    const rowSlugs = REVISION_FRESHNESS_ROWS.map((row) => row.rowSlug);
    expect(new Set(rowSlugs).size).toBe(rowSlugs.length);
  });

  it("covers every declared trigger kind at least once", () => {
    const usedTriggers = new Set(REVISION_FRESHNESS_ROWS.map((row) => row.trigger));
    for (const trigger of REVISION_FRESHNESS_TRIGGER_KINDS) {
      expect(usedTriggers).toContain(trigger);
    }
  });

  it("unknowns the revision and closes the gate for every graph hint row", () => {
    const graphHintRows = REVISION_FRESHNESS_ROWS.filter((row) => row.trigger === "graph-hint-received");
    expect(graphHintRows).toHaveLength(GRAPH_MUTATION_KINDS.length);
    for (const row of graphHintRows) {
      expect(row.revisionBatonOutcome).toBe("unknown-then-recovered-by-accepted-apply");
      expect(row.mutationGateOutcome).toBe("closed-until-accepted-apply");
    }
  });

  it("unknowns the revision and closes the gate for the title-updated hint row too", () => {
    const titleRow = REVISION_FRESHNESS_ROWS.find((row) => row.trigger === "title-hint-received");
    expect(titleRow).toBeDefined();
    expect(titleRow?.mutationKind).toBe(TITLE_MUTATION_KIND);
    expect(titleRow?.revisionBatonOutcome).toBe("unknown-then-recovered-by-accepted-apply");
    expect(titleRow?.mutationGateOutcome).toBe("closed-until-accepted-apply");
  });

  it("fixes the 409 row as unknown-revision, gate-closed, and no-auto-retry", () => {
    const conflictRow = REVISION_FRESHNESS_ROWS.find((row) => row.trigger === "conflict-409");
    expect(conflictRow).toBeDefined();
    expect(conflictRow?.revisionBatonOutcome).toBe("unknown-then-recovered-by-accepted-apply");
    expect(conflictRow?.mutationGateOutcome).toBe("closed-until-accepted-apply");
    expect(conflictRow?.retryOutcome).toBe("no-auto-retry-preserve-local-state");
  });

  it("only opens the gate on accepted-apply-success", () => {
    const gateOpeningRows = REVISION_FRESHNESS_ROWS.filter((row) => row.mutationGateOutcome === "unaffected");
    expect(gateOpeningRows.map((row) => row.trigger)).toEqual(["accepted-apply-success"]);
  });

  it("keeps the revision baton unchanged (non-effect) for apply failure, stale completion, and unsafe local state", () => {
    const nonEffectTriggers: readonly string[] = [
      "accepted-apply-failure",
      "accepted-apply-stale-completion",
      "accepted-apply-unsafe-local-state",
    ];
    const nonEffectRows = REVISION_FRESHNESS_ROWS.filter((row) => nonEffectTriggers.includes(row.trigger));
    expect(nonEffectRows).toHaveLength(nonEffectTriggers.length);
    for (const row of nonEffectRows) {
      expect(row.revisionBatonOutcome).toBe("unchanged-non-effect");
      expect(row.mutationGateOutcome).toBe("closed-until-accepted-apply");
    }
  });

  it("uses only the closed revision-baton, gate, and retry vocabularies", () => {
    for (const row of REVISION_FRESHNESS_ROWS) {
      expect(REVISION_BATON_OUTCOME_KINDS).toContain(row.revisionBatonOutcome);
      expect(MUTATION_GATE_OUTCOME_KINDS).toContain(row.mutationGateOutcome);
      expect(RETRY_OUTCOME_KINDS).toContain(row.retryOutcome);
    }
  });
});
