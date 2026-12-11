import { describe, expect, it } from "vitest";
import { runCheckForSource } from "./check-closed-contract-widening-required-scenario-public-shape";

const VALID_SOURCE = `
declare const requiredAuditScenarioIdBrand: unique symbol;
export type RequiredAuditScenarioId = string & {
  readonly [requiredAuditScenarioIdBrand]: "RequiredAuditScenarioId";
};
export type RequiredScenarioSource = "required_acceptance";
export type RequiredScenarioCaseKind = "direct_variable_initializer";
export type RequiredScenarioDeclarationOrigin = "same_file";
export type RequiredScenarioSyntax = "variable_initializer";
export type RequiredScenarioTargetGraph = "direct_primitive";
export type RequiredScenarioExpectationKind = "supported_candidate";
export type RequiredScenarioClassification = "supported_positive";
export type RequiredScenarioReasonOrOrigin = "direct";
export type RequiredScenarioContractDestination = "variable_initializer";
export type RequiredScenarioContractBoundary = "none";
export type RequiredScenarioPayloadSource = "target_type_node";
export type RequiredScenarioCandidateFieldKey = "expression";
export type RequiredScenarioExtractorSource = "";
export type RequiredScenarioDecisionReason = "";

export interface RequiredAuditScenario {
  readonly id: RequiredAuditScenarioId;
  readonly expectedSources: readonly RequiredScenarioSource[];
  readonly caseKind: RequiredScenarioCaseKind;
  readonly declarationOrigin: RequiredScenarioDeclarationOrigin;
  readonly syntax: RequiredScenarioSyntax;
  readonly targetGraph: RequiredScenarioTargetGraph;
  readonly expectationKind: RequiredScenarioExpectationKind;
  readonly classification: RequiredScenarioClassification;
  readonly reasonOrOrigin: RequiredScenarioReasonOrOrigin;
  readonly contractDestination: RequiredScenarioContractDestination;
  readonly contractBoundary: RequiredScenarioContractBoundary;
  readonly contractPayloadSource: RequiredScenarioPayloadSource;
  readonly requiredCandidateFields: readonly RequiredScenarioCandidateFieldKey[];
  readonly expectedExtractorSource: RequiredScenarioExtractorSource;
  readonly expectedDecisionReason: RequiredScenarioDecisionReason;
}
`;

describe("closed contract widening required scenario public shape", () => {
  it("accepts the generated required scenario public contract shape", () => {
    expect(runCheckForSource(VALID_SOURCE)).toEqual([]);
  });

  it("accepts closed string literal union vocabulary aliases", () => {
    const source = VALID_SOURCE.replace(
      'export type RequiredScenarioSource = "required_acceptance";',
      'export type RequiredScenarioSource = "required_acceptance" | "schema_contract";',
    );

    expect(runCheckForSource(source)).toEqual([]);
  });

  it("rejects a plain primitive required scenario id alias", () => {
    const source = VALID_SOURCE.replace(
      `export type RequiredAuditScenarioId = string & {
  readonly [requiredAuditScenarioIdBrand]: "RequiredAuditScenarioId";
};`,
      "export type RequiredAuditScenarioId = string;",
    );

    expect(runCheckForSource(source)).toEqual(
      expect.arrayContaining([
        expect.objectContaining({
          message: expect.stringContaining("RequiredAuditScenarioId must remain a branded string alias"),
        }),
      ]),
    );
  });

  it("rejects a plain primitive required scenario vocabulary alias", () => {
    const source = VALID_SOURCE.replace(
      'export type RequiredScenarioSource = "required_acceptance";',
      "export type RequiredScenarioSource = string;",
    );

    expect(runCheckForSource(source)).toEqual(
      expect.arrayContaining([
        expect.objectContaining({
          message: "RequiredScenarioSource must remain a closed string literal union",
        }),
      ]),
    );
  });

  it("rejects required scenario vocabulary aliases widened with string", () => {
    const source = VALID_SOURCE.replace(
      'export type RequiredScenarioCaseKind = "direct_variable_initializer";',
      'export type RequiredScenarioCaseKind = "direct_variable_initializer" | string;',
    );

    expect(runCheckForSource(source)).toEqual(
      expect.arrayContaining([
        expect.objectContaining({
          message: "RequiredScenarioCaseKind must remain a closed string literal union",
        }),
      ]),
    );
  });

  it("rejects required candidate field aliases widened to plain primitives", () => {
    const source = VALID_SOURCE.replace(
      'export type RequiredScenarioCandidateFieldKey = "expression";',
      "export type RequiredScenarioCandidateFieldKey = string;",
    );

    expect(runCheckForSource(source)).toEqual(
      expect.arrayContaining([
        expect.objectContaining({
          message: "RequiredScenarioCandidateFieldKey must remain a closed string literal union",
        }),
      ]),
    );
  });

  it("rejects a plain primitive RequiredAuditScenario.id field", () => {
    const source = VALID_SOURCE.replace("readonly id: RequiredAuditScenarioId;", "readonly id: string;");

    expect(runCheckForSource(source)).toEqual(
      expect.arrayContaining([
        expect.objectContaining({
          message: "RequiredAuditScenario.id has type 'string', expected 'RequiredAuditScenarioId'",
        }),
      ]),
    );
  });

  it("rejects plain primitive required scenario source arrays", () => {
    const source = VALID_SOURCE.replace(
      "readonly expectedSources: readonly RequiredScenarioSource[];",
      "readonly expectedSources: readonly string[];",
    );

    expect(runCheckForSource(source)).toEqual(
      expect.arrayContaining([
        expect.objectContaining({
          message:
            "RequiredAuditScenario.expectedSources has type 'readonly string[]', expected 'readonly RequiredScenarioSource[]'",
        }),
      ]),
    );
  });

  it("rejects plain primitive required candidate field arrays", () => {
    const source = VALID_SOURCE.replace(
      "readonly requiredCandidateFields: readonly RequiredScenarioCandidateFieldKey[];",
      "readonly requiredCandidateFields: readonly string[];",
    );

    expect(runCheckForSource(source)).toEqual(
      expect.arrayContaining([
        expect.objectContaining({
          message:
            "RequiredAuditScenario.requiredCandidateFields has type 'readonly string[]', expected 'readonly RequiredScenarioCandidateFieldKey[]'",
        }),
      ]),
    );
  });

  it("rejects uncovered public fields on RequiredAuditScenario", () => {
    const source = VALID_SOURCE.replace(
      "  readonly expectedDecisionReason: RequiredScenarioDecisionReason;",
      "  readonly expectedDecisionReason: RequiredScenarioDecisionReason;\n  readonly newContractField: string;",
    );

    expect(runCheckForSource(source)).toEqual(
      expect.arrayContaining([
        expect.objectContaining({
          message: "RequiredAuditScenario.newContractField is not covered by the generated public shape guard",
        }),
      ]),
    );
  });
});
