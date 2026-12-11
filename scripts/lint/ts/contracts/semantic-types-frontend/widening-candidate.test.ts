import type ts from "@typescript/typescript6";
import { afterAll, describe, expect, it } from "vitest";
import { RESOLVER_INVENTORY_ROWS } from "../closed-contract-widening/inventory";
import {
  CANDIDATE_FIELD_KEYS,
  type ResolverInventoryRow,
  type SupportedCandidateContract,
} from "../closed-contract-widening/inventory-schema";
import {
  boundaryMetadataForTrustedEvidence,
  classifyTargetOrigin,
  type DestinationEvidence,
  destinationEvidenceForExpression,
  type ExpressionWideningCandidate,
  expressionWideningAnalysisForExpression,
  scanExpressionWideningCandidates,
} from "./widening";
import {
  assertCompleteCandidate,
  CANDIDATE_FIELD_ASSERTIONS,
  expressionByOracle,
} from "./widening-candidate-assertions.test-support";
import {
  OBJECT_CANDIDATE_EVIDENCE_EXPECTATIONS,
  objectCandidateEvidenceExpectation,
} from "./widening-candidate-oracles.test-support";
import { type ExtractorRowOracle, rowOracles } from "./widening-extractor-oracles.test-support";
import { cleanupWideningFixtureTempDirs, wideningFixtureProgramForGroups } from "./widening-harness";

afterAll(cleanupWideningFixtureTempDirs);

const oracleForRow = (row: ResolverInventoryRow): ExtractorRowOracle => {
  const oracle = rowOracles[String(row.scenario.id)];
  if (!oracle) throw new Error(`missing candidate row oracle for ${String(row.scenario.id)}`);
  return oracle;
};

const targetTypeNodeFromEvidence = (evidence: DestinationEvidence): ts.TypeNode | undefined => {
  if (evidence.source === "call_argument" || evidence.source === "spread_to_rest_argument") {
    return evidence.parameterSlot.kind === "exact_parameter_slot" ||
      evidence.parameterSlot.kind === "unavailable_parameter_slot"
      ? evidence.parameterSlot.parameterTypeNode
      : undefined;
  }
  if (evidence.source === "object_property") return evidence.leafEvidence?.typeNode;
  if (evidence.source === "jsx_prop") {
    return evidence.propSlot.kind === "exact_jsx_prop_slot" ? evidence.propSlot.propTypeNode : undefined;
  }
  return evidence.leafTypeNode;
};

const targetDeclarationFromEvidence = (evidence: DestinationEvidence): ts.Declaration | undefined => {
  if (evidence.source === "call_argument" || evidence.source === "spread_to_rest_argument") {
    return evidence.parameterSlot.kind === "exact_parameter_slot" ||
      evidence.parameterSlot.kind === "unavailable_parameter_slot"
      ? evidence.parameterSlot.parameterDeclaration
      : undefined;
  }
  if (evidence.source === "object_property") return evidence.leafEvidence?.declaration;
  if (evidence.source === "jsx_prop") {
    return evidence.propSlot.kind === "exact_jsx_prop_slot" ? evidence.propSlot.propDeclaration : undefined;
  }
  return evidence.leafDeclaration;
};

const assertPayloadSource = (
  candidate: ExpressionWideningCandidate,
  evidence: DestinationEvidence,
  payloadSource: SupportedCandidateContract["payloadSource"] | "target_type",
): void => {
  if (payloadSource === "target_type") {
    expect(candidate.target.type).toBe(evidence.targetType);
    return;
  }
  if (payloadSource === "target_type_node") {
    expect(candidate.target.typeNode).toBeDefined();
    expect(candidate.target.typeNode).toBe(targetTypeNodeFromEvidence(evidence));
    return;
  }
  if (payloadSource === "target_declaration") {
    expect(candidate.target.declaration).toBeDefined();
    expect(candidate.target.declaration).toBe(targetDeclarationFromEvidence(evidence));
    return;
  }
  expect(evidence.source).toBe("object_property");
  if (evidence.source !== "object_property") return;
  expect(candidate.target.typeNode).toBe(evidence.leafEvidence?.typeNode);
  expect(candidate.target.declaration).toBe(evidence.leafEvidence?.declaration);
};

const assertNoCandidateIntegration = (
  row: ResolverInventoryRow,
  evidence: DestinationEvidence | undefined,
  analysis: ReturnType<typeof expressionWideningAnalysisForExpression>,
  checker: ts.TypeChecker,
  program: ts.Program,
): void => {
  const expectation = row.stageExpectations.candidateIntegration;
  if (expectation.kind !== "no_candidate") throw new Error("expected a no-candidate contract");
  if (row.stageExpectations.extractor.kind === "no_evidence_expected") {
    expect(evidence).toBeUndefined();
    expect(analysis).toEqual({ kind: "none" });
    return;
  }
  expect(evidence).toBeDefined();
  if (!evidence) return;
  const targetOrigin = classifyTargetOrigin(evidence, { checker, program });
  expect(targetOrigin).toEqual({ kind: "rejected", reason: expectation.reason });
  expect(analysis).toEqual({ kind: "rejected", evidence, targetOrigin });
};

const assertCandidateIntegration = (
  row: ResolverInventoryRow,
  evidence: DestinationEvidence | undefined,
  analysis: ReturnType<typeof expressionWideningAnalysisForExpression>,
  sourceFile: ts.SourceFile,
  checker: ts.TypeChecker,
  program: ts.Program,
): void => {
  const expectation = row.stageExpectations.candidateIntegration;
  if (expectation.kind === "no_candidate") throw new Error("expected a candidate contract");
  expect(evidence).toBeDefined();
  expect(analysis.kind).toBe("candidate");
  if (!evidence || analysis.kind !== "candidate") return;
  const { candidateContract } = expectation;
  expect(row.expectation.kind === "supported_candidate" || row.expectation.kind === "metadata_unavailable").toBe(true);
  if (row.expectation.kind !== "supported_candidate" && row.expectation.kind !== "metadata_unavailable") return;
  expect(candidateContract.destination).toBe(evidence.source);
  expect(analysis.candidate.origin).toBe(row.expectation.origin);
  const objectExpectation = objectCandidateEvidenceExpectation(String(row.scenario.id));
  assertCompleteCandidate(analysis.candidate, evidence, candidateContract.requiredCandidateFields, objectExpectation);
  assertPayloadSource(analysis.candidate, evidence, candidateContract.payloadSource);

  const targetOrigin = classifyTargetOrigin(evidence, { checker, program });
  expect(targetOrigin.kind).toBe("trusted");
  const metadata = boundaryMetadataForTrustedEvidence(evidence, targetOrigin);
  if (row.stageExpectations.metadata.kind === "not_applicable") {
    expect(analysis.candidate.boundaryMetadata).toBeUndefined();
  } else {
    expect(analysis.candidate.boundaryMetadata).toEqual(metadata);
  }

  const scanned = scanExpressionWideningCandidates(sourceFile, { checker, program }).find(
    (candidate) => candidate.expression === evidence.expression,
  );
  expect(scanned).toBeDefined();
  if (!scanned) return;
  assertCompleteCandidate(scanned, evidence, candidateContract.requiredCandidateFields, objectExpectation);
};

const candidateIntegrationPrograms = wideningFixtureProgramForGroups(
  RESOLVER_INVENTORY_ROWS.map((row) => {
    const oracle = oracleForRow(row);
    return {
      groupId: String(row.scenario.id),
      files: oracle.sourceFiles,
      entryFilePath: oracle.entryFilePath ?? "sample.tsx",
    };
  }),
);

describe("complete expression widening candidate integration", () => {
  it("owns an assertion for every closed CandidateFieldKey", () => {
    expect(Object.keys(CANDIDATE_FIELD_ASSERTIONS).sort()).toEqual([...CANDIDATE_FIELD_KEYS].sort());
  });

  it("owns an independent semantic oracle for every required object evidence row", () => {
    const requiredRows = RESOLVER_INVENTORY_ROWS.filter((row) => {
      const expectation = row.stageExpectations.candidateIntegration;
      return (
        expectation.kind !== "no_candidate" &&
        expectation.candidateContract.requiredCandidateFields.includes("evidence.owner")
      );
    }).map((row) => String(row.scenario.id));
    expect(Object.keys(OBJECT_CANDIDATE_EVIDENCE_EXPECTATIONS).sort()).toEqual(requiredRows.sort());
  });

  it.each(RESOLVER_INVENTORY_ROWS.map((row) => [row.scenario.id, row] as const))(
    "consumes stageExpectations.candidateIntegration for %s",
    (_id, row) => {
      const oracle = oracleForRow(row);
      const shared = candidateIntegrationPrograms.get(String(row.scenario.id));
      if (!shared) throw new Error(`missing shared program for ${String(row.scenario.id)}`);
      const { checker, program, sourceFile } = shared;
      const expression = expressionByOracle(sourceFile, oracle);
      const evidence = destinationEvidenceForExpression(expression, { checker, program });
      const analysis = expressionWideningAnalysisForExpression(expression, { checker, program });
      const expectation = row.stageExpectations.candidateIntegration;

      if (expectation.kind === "no_candidate") {
        assertNoCandidateIntegration(row, evidence, analysis, checker, program);
        return;
      }
      assertCandidateIntegration(row, evidence, analysis, sourceFile, checker, program);
    },
  );
});
