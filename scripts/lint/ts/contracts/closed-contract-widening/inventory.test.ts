import { describe, expect, it } from "vitest";
import { runCheck, runCheckForRows } from "./check-closed-contract-widening-inventory";
import { RESOLVER_INVENTORY_ROWS } from "./inventory";
import { REQUIRED_AUDIT_SCENARIO_ROWS, requiredAuditScenarioId } from "./inventory-required";

describe("closed contract widening inventory", () => {
  it("satisfies the stable inventory contract", () => {
    expect(runCheck()).toEqual([]);
  });

  it("fails when an audit-required scenario is missing from the actual inventory", () => {
    const rowsWithoutImportedObjectAlias = RESOLVER_INVENTORY_ROWS.filter(
      (row) => row.scenario.id !== "imported-alias-object-property",
    );

    expect(runCheckForRows(rowsWithoutImportedObjectAlias)).toEqual(
      expect.arrayContaining([
        expect.objectContaining({
          message: expect.stringContaining("required audit scenario identities mismatch"),
        }),
      ]),
    );
  });

  it("keeps the required audit scenario oracle independent of the actual inventory builders", () => {
    // Regression: the required oracle must not be sourced from
    // (or structurally coupled to) the actual inventory's row builders or shared
    // candidate contract constants (`objectContract`, `jsxContract`, ...). It is
    // generated from `scripts/packages/closed_contract_widening/required_scenarios.py`,
    // a plain-literal transcription of the stable acceptance contract, so changing an actual-inventory
    // builder default cannot silently change what this oracle expects.
    expect(REQUIRED_AUDIT_SCENARIO_ROWS).not.toBe(RESOLVER_INVENTORY_ROWS);
    for (const scenario of REQUIRED_AUDIT_SCENARIO_ROWS) {
      expect(scenario).not.toHaveProperty("stageExpectations");
      expect(scenario).not.toHaveProperty("expectation");
      expect(typeof scenario.id).toBe("string");
      expect(typeof scenario.classification).toBe("string");
      expect(Array.isArray(scenario.expectedSources)).toBe(true);
    }
  });

  it("fails audit source traceability, not semantic identity, when scenario.sources drifts", () => {
    const drifted = RESOLVER_INVENTORY_ROWS.map((row) =>
      row.scenario.id === "imported-alias-object-property"
        ? {
            ...row,
            scenario: {
              ...row.scenario,
              sources: row.scenario.sources.filter((source) => source !== "review_finding"),
            },
          }
        : row,
    );

    const issues = runCheckForRows(drifted);
    expect(issues).toEqual(
      expect.arrayContaining([
        expect.objectContaining({
          message: expect.stringContaining("audit source traceability mismatch"),
        }),
      ]),
    );
    expect(issues).not.toEqual(
      expect.arrayContaining([
        expect.objectContaining({
          message: expect.stringContaining("required audit scenario identities mismatch"),
        }),
      ]),
    );
  });

  it("requires reasons for audit source traceability allowlist entries", () => {
    expect(
      runCheckForRows(RESOLVER_INVENTORY_ROWS, REQUIRED_AUDIT_SCENARIO_ROWS, [
        {
          id: requiredAuditScenarioId("imported-alias-object-property"),
          expectedSources: ["review_finding"],
          reason: "",
        },
      ]),
    ).toEqual(
      expect.arrayContaining([
        expect.objectContaining({
          message: expect.stringContaining("audit source traceability allowlist entries need a reason"),
        }),
      ]),
    );
  });

  it("requires notes for intentionally unused boundary metadata unavailable reasons", () => {
    expect(
      runCheckForRows(RESOLVER_INVENTORY_ROWS, REQUIRED_AUDIT_SCENARIO_ROWS, [], [{ reason: "unresolved", note: "" }]),
    ).toEqual(
      expect.arrayContaining([
        expect.objectContaining({
          message: expect.stringContaining("unused boundary metadata unavailable reasons need a note"),
        }),
      ]),
    );
  });

  it.each([
    [
      "extractor.source",
      (row: (typeof RESOLVER_INVENTORY_ROWS)[number]) =>
        row.stageExpectations.extractor.kind === "evidence_expected"
          ? {
              ...row,
              stageExpectations: {
                ...row.stageExpectations,
                extractor: { kind: "evidence_expected" as const, source: "call_argument" as const },
              },
            }
          : row,
    ],
    [
      "classifier.origin",
      (row: (typeof RESOLVER_INVENTORY_ROWS)[number]) =>
        row.stageExpectations.classifier.kind === "trusted_origin"
          ? {
              ...row,
              stageExpectations: {
                ...row.stageExpectations,
                classifier: { kind: "trusted_origin" as const, origin: "direct" as const },
              },
            }
          : row,
    ],
    [
      "candidateIntegration.candidateContract.requiredCandidateFields",
      (row: (typeof RESOLVER_INVENTORY_ROWS)[number]) =>
        row.stageExpectations.candidateIntegration.kind === "complete_candidate"
          ? {
              ...row,
              stageExpectations: {
                ...row.stageExpectations,
                candidateIntegration: {
                  kind: "complete_candidate" as const,
                  candidateContract: {
                    ...row.stageExpectations.candidateIntegration.candidateContract,
                    requiredCandidateFields: [],
                  },
                },
              },
            }
          : row,
    ],
  ])("fails when an actual row's stageExpectations.%s drifts from scenario + expectation", (_label, mutate) => {
    // Regression: stageExpectations must equal
    // deriveStageExpectations(scenario, expectation); hand-editing any stage field
    // away from that must be caught even though the required oracle itself only
    // freezes scenario + expectation.
    const mutated = RESOLVER_INVENTORY_ROWS.map((row) =>
      row.scenario.id === "imported-alias-object-property" ? mutate(row) : row,
    );

    expect(runCheckForRows(mutated)).toEqual(
      expect.arrayContaining([
        expect.objectContaining({
          message: expect.stringContaining("stageExpectations does not match scenario + expectation"),
        }),
      ]),
    );
  });

  it("fails when a required scenario is missing from the required oracle even if the actual inventory still has it", () => {
    const requiredWithoutImportedObjectAlias = REQUIRED_AUDIT_SCENARIO_ROWS.filter(
      (scenario) => scenario.id !== "imported-alias-object-property",
    );

    expect(runCheckForRows(RESOLVER_INVENTORY_ROWS, requiredWithoutImportedObjectAlias)).toEqual(
      expect.arrayContaining([
        expect.objectContaining({
          message: expect.stringContaining("required audit scenario identities mismatch"),
        }),
      ]),
    );
  });

  it("fails when the required oracle contains duplicate scenario ids", () => {
    const duplicatedRequired = [...REQUIRED_AUDIT_SCENARIO_ROWS, REQUIRED_AUDIT_SCENARIO_ROWS[0]];

    expect(runCheckForRows(RESOLVER_INVENTORY_ROWS, duplicatedRequired)).toEqual(
      expect.arrayContaining([
        expect.objectContaining({
          message: expect.stringContaining("required audit scenario ids contains duplicate values"),
        }),
      ]),
    );
  });

  it("fails when an actual row's requiredCandidateFields are weakened", () => {
    // Regression: comparing only contract_boundary let
    // requiredCandidateFields silently drift without being caught.
    const weakened = RESOLVER_INVENTORY_ROWS.map((row) => {
      if (row.scenario.id !== "imported-alias-object-property") return row;
      if (row.expectation.kind !== "supported_candidate") return row;
      return {
        ...row,
        expectation: {
          ...row.expectation,
          candidateContract: {
            ...row.expectation.candidateContract,
            requiredCandidateFields: [],
          },
        },
      };
    });

    expect(runCheckForRows(weakened)).toEqual(
      expect.arrayContaining([
        expect.objectContaining({
          message: expect.stringContaining("required audit scenario identities mismatch"),
        }),
      ]),
    );
  });

  it("fails when an actual row's stageExpectations.metadata.boundary drifts from its candidateContract.boundary", () => {
    // Regression: this drift is now caught by
    // checkStageExpectationsAreDerived (stageExpectations must equal
    // deriveStageExpectations(scenario, expectation)), not by the required oracle's
    // identity comparison.
    const drifted = RESOLVER_INVENTORY_ROWS.map((row) => {
      if (row.scenario.id !== "imported-alias-object-property") return row;
      if (row.stageExpectations.metadata.kind !== "exact") return row;
      return {
        ...row,
        stageExpectations: {
          ...row.stageExpectations,
          metadata: { ...row.stageExpectations.metadata, boundary: "exact_call_parameter" as const },
        },
      };
    });

    expect(runCheckForRows(drifted)).toEqual(
      expect.arrayContaining([
        expect.objectContaining({
          message: expect.stringContaining("stageExpectations does not match scenario + expectation"),
        }),
      ]),
    );
  });

  it("fails via the required oracle (not only checkStageExpectationsAreDerived) when a rejected row's extractor.source is wrong", () => {
    // Regression: checkStageExpectationsAreDerived() only proves
    // stageExpectations equals deriveStageExpectations(scenario, expectation) - it
    // recomputes the same function the builder used to produce the row, so on its own
    // it cannot distinguish "hand-edited away from a correct derivation" from "the
    // derivation itself (sourceForSyntax()) has a wrong syntax -> extractor source
    // mapping". A row built with an internally-consistent but wrong stageExpectations
    // (as deriveStageExpectations would produce if sourceForSyntax() had this bug)
    // must still be rejected, and specifically by the required-oracle identity check
    // (expectedExtractorSource), which is the check whose only job is verifying the
    // mapping itself rather than internal self-consistency.
    const drifted = RESOLVER_INVENTORY_ROWS.map((row) => {
      if (row.scenario.id !== "generic-alias-same-file") return row;
      if (row.stageExpectations.extractor.kind !== "evidence_expected") return row;
      // generic-alias-same-file has syntax "call_argument"; the correct extractor
      // source is "call_argument". Simulate sourceForSyntax() wrongly mapping
      // call_argument -> object_property.
      return {
        ...row,
        stageExpectations: {
          ...row.stageExpectations,
          extractor: { kind: "evidence_expected" as const, source: "object_property" as const },
        },
      };
    });

    const issues = runCheckForRows(drifted);
    expect(issues).toEqual(
      expect.arrayContaining([
        expect.objectContaining({
          message: expect.stringContaining("required audit scenario identities mismatch"),
        }),
      ]),
    );
  });

  it("fails via the required oracle (not only checkStageExpectationsAreDerived) when an out-of-scope row's decision.reason is wrong", () => {
    // Regression: same rationale as the extractor.source case
    // above, for decisionReasonForOutOfScope()'s out-of-scope reason -> decision reason
    // mapping. primitive-type-exempt-non-interference's correct decision reason is
    // "no_facts"; simulate decisionReasonForOutOfScope() wrongly mapping it to
    // "exemption" instead (the reason closed-contract-boundary-exempt-tag uses).
    const drifted = RESOLVER_INVENTORY_ROWS.map((row) => {
      if (row.scenario.id !== "primitive-type-exempt-non-interference") return row;
      if (row.stageExpectations.decision.kind !== "no_issue_expected") return row;
      return {
        ...row,
        stageExpectations: {
          ...row.stageExpectations,
          decision: { kind: "no_issue_expected" as const, reason: "exemption" as const },
        },
      };
    });

    const issues = runCheckForRows(drifted);
    expect(issues).toEqual(
      expect.arrayContaining([
        expect.objectContaining({
          message: expect.stringContaining("required audit scenario identities mismatch"),
        }),
      ]),
    );
  });

  it("keeps policy-only exemption rows out of the base candidate decision path", () => {
    const row = RESOLVER_INVENTORY_ROWS.find(
      (candidate) => candidate.scenario.id === "closed-contract-boundary-exempt-tag",
    );
    expect(row?.stageExpectations.decision).toEqual({ kind: "no_issue_expected", reason: "no_facts" });
  });

  it("freezes imported object alias and JSX props alias as exact metadata positives", () => {
    const rows = new Map(RESOLVER_INVENTORY_ROWS.map((row) => [String(row.scenario.id), row]));
    expect(rows.get("imported-alias-object-property")?.stageExpectations.metadata).toEqual({
      kind: "exact",
      boundary: "exact_object_property",
    });
    expect(rows.get("imported-alias-jsx-props")?.stageExpectations.metadata).toEqual({
      kind: "exact",
      boundary: "exact_jsx_prop",
    });
  });

  it("keeps direct concrete arrays and tuples out of facts for the initial 09 scope", () => {
    const arrayRows = RESOLVER_INVENTORY_ROWS.filter((row) =>
      ["direct_concrete_array", "direct_concrete_tuple"].includes(row.scenario.targetGraph),
    );
    expect(arrayRows).toHaveLength(2);
    expect(
      arrayRows.map((row) => ({
        classification: row.expectation.classification,
        reason: row.expectation.kind === "rejected" ? row.expectation.reason : undefined,
        facts: row.stageExpectations.facts,
      })),
    ).toEqual([
      {
        classification: "future_rejection",
        reason: "future_direct_concrete_container_target",
        facts: { kind: "no_facts_expected", reason: "no_candidate" },
      },
      {
        classification: "future_rejection",
        reason: "future_direct_concrete_container_target",
        facts: { kind: "no_facts_expected", reason: "no_candidate" },
      },
    ]);
  });
});
