import ts from "@typescript/typescript6";
import { afterAll, describe, expect, it } from "vitest";
import { RESOLVER_INVENTORY_ROWS } from "../closed-contract-widening/inventory";
import type {
  CandidateFieldKey,
  ExactBoundaryShape,
  MetadataUnavailableCandidateContract,
  ResolverInventoryRow,
  SupportedCandidateContract,
} from "../closed-contract-widening/inventory-schema";
import {
  boundaryMetadataForTrustedEvidence,
  classifyTargetOrigin,
  type DestinationEvidence,
  destinationEvidenceForExpression,
  type ExactBoundaryCandidateMetadata,
  type ExpressionWideningScanContext,
} from "./widening";
import {
  type AssertionContext,
  assertAllExpectedOracleFieldsConsumed,
  assertDestinationSpecificFields,
  consumeExpectedField,
} from "./widening-extractor-assertions.test-support";
import { type ExtractorRowOracle, rowOracles } from "./widening-extractor-oracles.test-support";
import { cleanupWideningFixtureTempDirs, expressionByText, wideningFixtureProgramForGroups } from "./widening-harness";

afterAll(cleanupWideningFixtureTempDirs);

const isDeclarationName = (node: ts.Node): boolean => {
  const { parent } = node;
  return (
    (ts.isVariableDeclaration(parent) || ts.isFunctionDeclaration(parent) || ts.isParameter(parent)) &&
    parent.name === node
  );
};

const expressionByOracle = (sourceFile: ts.SourceFile, oracle: ExtractorRowOracle): ts.Expression => {
  if (oracle.selectedExpressionOccurrence === undefined) return expressionByText(sourceFile, oracle.selectedExpression);
  const matches: ts.Expression[] = [];
  const visit = (node: ts.Node): void => {
    if (ts.isExpression(node) && !isDeclarationName(node) && node.getText() === oracle.selectedExpression) {
      matches.push(node);
    }
    ts.forEachChild(node, visit);
  };
  visit(sourceFile);
  const match = matches[oracle.selectedExpressionOccurrence];
  if (!match) throw new Error(`missing expression ${oracle.selectedExpression}`);
  return match;
};

const oracleForRow = (row: ResolverInventoryRow): ExtractorRowOracle => {
  const oracle = rowOracles[String(row.scenario.id)];
  if (!oracle) throw new Error(`missing extractor row oracle for ${String(row.scenario.id)}`);
  return oracle;
};

const expectedBoundaryKind = (boundary: ExactBoundaryShape): ExactBoundaryCandidateMetadata["kind"] => {
  if (boundary === "exact_call_parameter") return "call_parameter";
  if (boundary === "exact_object_property") return "object_property";
  return "jsx_prop";
};

type MetadataCandidateField = Extract<CandidateFieldKey, `boundaryMetadata.${string}`>;

const EXPECTED_METADATA_FIELDS = {
  exact_call_parameter: ["boundaryMetadata.exact", "boundaryMetadata.metadata.parameterDeclaration"],
  exact_jsx_prop: [
    "boundaryMetadata.exact",
    "boundaryMetadata.metadata.propDeclaration",
    "boundaryMetadata.metadata.componentDeclaration",
  ],
  exact_object_property: ["boundaryMetadata.exact", "boundaryMetadata.metadata.propertyDeclaration"],
  unavailable: ["boundaryMetadata.unavailable"],
} as const satisfies Record<ExactBoundaryShape | "unavailable", readonly MetadataCandidateField[]>;

const metadataFieldsForContract = (
  contract: SupportedCandidateContract | MetadataUnavailableCandidateContract,
): readonly MetadataCandidateField[] =>
  contract.requiredCandidateFields.filter((field): field is MetadataCandidateField =>
    field.startsWith("boundaryMetadata."),
  );

const expectMetadataFields = (
  contract: SupportedCandidateContract | MetadataUnavailableCandidateContract,
  expected: readonly MetadataCandidateField[],
): void => {
  expect([...metadataFieldsForContract(contract)].sort()).toEqual([...expected].sort());
};

const assertExactCandidateContract = (
  row: ResolverInventoryRow,
  boundary: ExactBoundaryShape,
  evidence: DestinationEvidence,
): void => {
  expect(row.expectation.kind).toBe("supported_candidate");
  if (row.expectation.kind !== "supported_candidate") return;
  const { candidateContract } = row.expectation;
  expect(candidateContract.boundary).toBe(boundary);
  expect(candidateContract.destination).toBe(evidence.source);
  expectMetadataFields(candidateContract, EXPECTED_METADATA_FIELDS[boundary]);

  if (boundary === "exact_call_parameter") {
    expect(candidateContract.payloadSource).toBe("target_declaration");
    expect(evidence.source).toBe("call_argument");
    if (evidence.source !== "call_argument") return;
    expect(evidence.parameterSlot.kind).toBe("exact_parameter_slot");
    return;
  }
  if (boundary === "exact_object_property") {
    expect(candidateContract.payloadSource).toBe("owner_leaf_evidence");
    expect(evidence.source).toBe("object_property");
    if (evidence.source !== "object_property") return;
    expect(evidence.ownerEvidence?.declaration).toBe(evidence.parameterDeclaration);
    expect(evidence.ownerEvidence?.typeNode).toBeDefined();
    expect(evidence.propertySlot.kind).toBe("exact_object_property_slot");
    if (evidence.propertySlot.kind !== "exact_object_property_slot") return;
    expect(evidence.leafEvidence?.declaration).toBe(evidence.propertySlot.propertyDeclaration);
    expect(evidence.leafEvidence?.typeNode).toBe(evidence.propertySlot.propertyTypeNode);
    return;
  }
  expect(candidateContract.payloadSource).toBe("target_declaration");
  expect(evidence.source).toBe("jsx_prop");
  if (evidence.source !== "jsx_prop") return;
  expect(evidence.propSlot.kind).toBe("exact_jsx_prop_slot");
};

const assertExactMetadata = (
  metadata: ExactBoundaryCandidateMetadata,
  boundary: ExactBoundaryShape,
  evidence: DestinationEvidence,
): void => {
  expect(metadata.kind).toBe(expectedBoundaryKind(boundary));
  if (metadata.kind === "call_parameter") {
    expect(evidence.source).toBe("call_argument");
    if (evidence.source !== "call_argument") return;
    expect(evidence.parameterSlot.kind).toBe("exact_parameter_slot");
    if (evidence.parameterSlot.kind !== "exact_parameter_slot") return;
    expect(metadata.callExpression).toBe(evidence.callExpression);
    expect(metadata.parameterDeclaration).toBe(evidence.parameterSlot.parameterDeclaration);
    expect(metadata.argumentIndex).toBe(evidence.argumentIndex);
    expect(metadata.parameterName).toBe(evidence.parameterSlot.parameterName);
    expect(metadata.calleeDeclaration).toBe(evidence.calleeDeclaration);
    return;
  }
  if (metadata.kind === "object_property") {
    expect(evidence.source).toBe("object_property");
    if (evidence.source !== "object_property") return;
    expect(evidence.propertySlot.kind).toBe("exact_object_property_slot");
    if (evidence.propertySlot.kind !== "exact_object_property_slot") return;
    expect(metadata.objectProperty).toBe(evidence.objectProperty);
    expect(metadata.propertyDeclaration).toBe(evidence.propertySlot.propertyDeclaration);
    expect(metadata.propertyName).toBe(evidence.propertyName);
    expect(metadata.containingCallExpression).toBe(evidence.containingCallExpression);
    expect(metadata.argumentIndex).toBe(evidence.argumentIndex);
    expect(metadata.parameterDeclaration).toBe(evidence.parameterDeclaration);
    expect(metadata.calleeDeclaration).toBe(evidence.calleeDeclaration);
    return;
  }
  expect(evidence.source).toBe("jsx_prop");
  if (evidence.source !== "jsx_prop") return;
  expect(evidence.propSlot.kind).toBe("exact_jsx_prop_slot");
  if (evidence.propSlot.kind !== "exact_jsx_prop_slot") return;
  expect(metadata.jsxAttribute).toBe(evidence.jsxAttribute);
  expect(metadata.propName).toBe(evidence.propName);
  expect(metadata.propDeclaration).toBe(evidence.propSlot.propDeclaration);
  expect(metadata.componentDeclaration).toBe(evidence.propSlot.componentDeclaration);
};

const assertUnavailableCandidateContract = (row: ResolverInventoryRow, evidence: DestinationEvidence): void => {
  expect(row.expectation.kind).toBe("metadata_unavailable");
  if (row.expectation.kind !== "metadata_unavailable") return;
  const { candidateContract } = row.expectation;
  expect(candidateContract.boundary).toBe("unavailable");
  expect(candidateContract.destination).toBe(evidence.source);
  expect(candidateContract.payloadSource).toBe("target_type");
  expectMetadataFields(candidateContract, EXPECTED_METADATA_FIELDS.unavailable);
  expect(evidence.targetType).toBeDefined();
  expect(row.stageExpectations.metadata).toEqual({
    kind: "unavailable",
    reason: row.expectation.unavailableReason,
  });
};

const assertNotApplicableMetadata = (
  row: ResolverInventoryRow,
  evidence: DestinationEvidence | undefined,
  context: ExpressionWideningScanContext,
): void => {
  if (row.stageExpectations.metadata.kind !== "not_applicable") return;
  if (row.stageExpectations.metadata.reason === "out_of_scope") {
    expect(evidence).toBeUndefined();
    return;
  }
  expect(evidence).toBeDefined();
  if (!evidence) return;
  const targetOrigin = classifyTargetOrigin(evidence, context);
  if (row.stageExpectations.metadata.reason === "rejected") {
    expect(row.expectation.kind).toBe("rejected");
    expect(targetOrigin).toEqual(row.stageExpectations.classifier);
  } else {
    expect(row.expectation.kind).toBe("supported_candidate");
    if (row.expectation.kind === "supported_candidate") {
      expect(row.expectation.candidateContract.boundary).toBe("none");
      expectMetadataFields(row.expectation.candidateContract, []);
      expect(targetOrigin).toEqual({ kind: "trusted", origin: row.expectation.origin });
    }
  }
  expect(boundaryMetadataForTrustedEvidence(evidence, targetOrigin)).toBeUndefined();
};

const assertApplicableMetadata = (
  row: ResolverInventoryRow,
  evidence: DestinationEvidence,
  context: ExpressionWideningScanContext,
): void => {
  const targetOrigin = classifyTargetOrigin(evidence, context);
  expect(row.stageExpectations.classifier.kind).toBe("trusted_origin");
  if (row.stageExpectations.classifier.kind !== "trusted_origin") return;
  expect(targetOrigin.kind).toBe("trusted");
  if (targetOrigin.kind !== "trusted") return;
  expect(targetOrigin.origin).toBe(row.stageExpectations.classifier.origin);
  const boundaryMetadata = boundaryMetadataForTrustedEvidence(evidence, targetOrigin);

  if (row.stageExpectations.metadata.kind === "unavailable") {
    assertUnavailableCandidateContract(row, evidence);
    expect(boundaryMetadata).toEqual({
      kind: "unavailable",
      reason: row.stageExpectations.metadata.reason,
    });
    return;
  }

  expect(row.stageExpectations.metadata.kind).toBe("exact");
  if (row.stageExpectations.metadata.kind !== "exact") return;
  assertExactCandidateContract(row, row.stageExpectations.metadata.boundary, evidence);
  expect(boundaryMetadata?.kind).toBe("exact");
  if (boundaryMetadata?.kind !== "exact") return;
  assertExactMetadata(boundaryMetadata.metadata, row.stageExpectations.metadata.boundary, evidence);
};

const assertEvidenceOracle = (
  evidence: DestinationEvidence | undefined,
  oracle: ExtractorRowOracle,
  entryFilePath: string,
): void => {
  const assertionContext: AssertionContext = { consumedExpectedFields: new Set(), entryFilePath };
  if (!evidence) {
    expect(oracle.expectedEvidence).toBe(false);
    consumeExpectedField(assertionContext, oracle, "expectedEvidence");
    assertAllExpectedOracleFieldsConsumed(oracle, assertionContext);
    return;
  }
  expect(oracle.expectedEvidence).not.toBe(false);
  assertDestinationSpecificFields(evidence, oracle, assertionContext);
  assertAllExpectedOracleFieldsConsumed(oracle, assertionContext);
};

const metadataRowPrograms = wideningFixtureProgramForGroups(
  RESOLVER_INVENTORY_ROWS.map((row) => {
    const oracle = oracleForRow(row);
    return {
      groupId: String(row.scenario.id),
      files: oracle.sourceFiles,
      entryFilePath: oracle.entryFilePath ?? "sample.tsx",
    };
  }),
);

describe("Boundary metadata resolver", () => {
  it.each(RESOLVER_INVENTORY_ROWS.map((row) => [row.scenario.id, row] as const))(
    "consumes stageExpectations.metadata for %s",
    (_id, row) => {
      const oracle = oracleForRow(row);
      const entryFilePath = oracle.entryFilePath ?? "sample.tsx";
      const shared = metadataRowPrograms.get(String(row.scenario.id));
      if (!shared) throw new Error(`missing shared program for ${String(row.scenario.id)}`);
      const { checker, program, sourceFile } = shared;
      const expression = expressionByOracle(sourceFile, oracle);
      const evidence = destinationEvidenceForExpression(expression, { checker, program });
      assertEvidenceOracle(evidence, oracle, entryFilePath);

      if (row.stageExpectations.metadata.kind === "not_applicable") {
        assertNotApplicableMetadata(row, evidence, { checker, program });
        return;
      }

      expect(evidence).toBeDefined();
      if (!evidence) return;
      assertApplicableMetadata(row, evidence, { checker, program });
    },
  );
});
