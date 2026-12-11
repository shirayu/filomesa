import ts from "@typescript/typescript6";
import { afterAll, describe, expect, it } from "vitest";
import { RESOLVER_INVENTORY_ROWS } from "../closed-contract-widening/inventory";
import type { ResolverInventoryRow } from "../closed-contract-widening/inventory-schema";
import {
  type BoundaryCandidateMetadata,
  type BoundaryMetadataResult,
  type DestinationEvidence,
  destinationEvidenceForExpression,
} from "./widening";
import {
  type AssertionContext,
  assertAllExpectedOracleFieldsConsumed,
  assertCandidateContractHandoff,
  assertDestinationSpecificFields,
  consumeExpectedField,
} from "./widening-extractor-assertions.test-support";
import { type ExtractorRowOracle, rowOracles } from "./widening-extractor-oracles.test-support";
import { cleanupWideningFixtureTempDirs, expressionByText, wideningFixtureProgramForGroups } from "./widening-harness";

afterAll(cleanupWideningFixtureTempDirs);

const sharedPrograms = wideningFixtureProgramForGroups(
  RESOLVER_INVENTORY_ROWS.map((row) => {
    const oracle = rowOracles[String(row.scenario.id)];
    if (!oracle) throw new Error(`missing extractor row oracle for ${String(row.scenario.id)}`);
    return {
      groupId: String(row.scenario.id),
      files: oracle.sourceFiles,
      entryFilePath: oracle.entryFilePath ?? "sample.tsx",
    };
  }),
);

type VariantKeys<T> = T extends unknown ? keyof T : never;
type ForbiddenEvidenceMetadataFields = Extract<VariantKeys<DestinationEvidence>, "boundary" | "boundaryMetadata">;
type ForbiddenEvidenceMetadataFieldTypes<T> = T extends unknown
  ? {
      readonly [Key in keyof T]-?: Extract<T[Key], BoundaryCandidateMetadata | BoundaryMetadataResult> extends never
        ? never
        : Key;
    }[keyof T]
  : never;
type ForbiddenEvidenceMetadataTypedFields = ForbiddenEvidenceMetadataFieldTypes<DestinationEvidence>;
type AssertNever<T extends never> = T;
const FORBIDDEN_EVIDENCE_METADATA_FIELDS: readonly AssertNever<ForbiddenEvidenceMetadataFields>[] = [];
const FORBIDDEN_EVIDENCE_METADATA_TYPED_FIELDS: readonly AssertNever<ForbiddenEvidenceMetadataTypedFields>[] = [];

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
  if (!match) {
    throw new Error(
      `expected expression ${oracle.selectedExpressionOccurrence} matching ${JSON.stringify(
        oracle.selectedExpression,
      )}, found ${matches.length}`,
    );
  }
  return match;
};

const isDeclarationName = (node: ts.Node): boolean => {
  const { parent } = node;
  return (
    (ts.isVariableDeclaration(parent) || ts.isFunctionDeclaration(parent) || ts.isParameter(parent)) &&
    parent.name === node
  );
};

const oracleForRow = (row: ResolverInventoryRow): ExtractorRowOracle => {
  const oracle = rowOracles[String(row.scenario.id)];
  if (!oracle) throw new Error(`missing extractor row oracle for ${String(row.scenario.id)}`);
  return oracle;
};

const assertOracleCoverage = (): void => {
  const actualIds = new Set(RESOLVER_INVENTORY_ROWS.map((row) => String(row.scenario.id)));
  const oracleIds = new Set(Object.keys(rowOracles));
  expect(oracleIds).toEqual(actualIds);
};

describe("DestinationEvidence extractor", () => {
  it("does not expose boundary metadata fields on DestinationEvidence", () => {
    expect(FORBIDDEN_EVIDENCE_METADATA_FIELDS).toEqual([]);
    expect(FORBIDDEN_EVIDENCE_METADATA_TYPED_FIELDS).toEqual([]);
  });

  it("has a row-specific oracle for every inventory row", () => {
    assertOracleCoverage();
  });

  it.each(RESOLVER_INVENTORY_ROWS.map((row) => [row.scenario.id, row] as const))(
    "consumes stageExpectations.extractor for %s",
    (_id, row) => {
      const oracle = oracleForRow(row);
      const entryFilePath = oracle.entryFilePath ?? "sample.tsx";
      const shared = sharedPrograms.get(String(row.scenario.id));
      if (!shared) throw new Error(`missing shared program for ${String(row.scenario.id)}`);
      const { checker, program, sourceFile } = shared;
      const expression = expressionByOracle(sourceFile, oracle);
      const evidence = destinationEvidenceForExpression(expression, { checker, program });

      if (row.stageExpectations.extractor.kind === "no_evidence_expected") {
        const context: AssertionContext = { consumedExpectedFields: new Set(), entryFilePath };
        expect(oracle.expectedEvidence).toBe(false);
        consumeExpectedField(context, oracle, "expectedEvidence");
        expect(evidence).toBeUndefined();
        expect(row.stageExpectations.extractor.reason).toBe("out_of_scope");
        assertAllExpectedOracleFieldsConsumed(oracle, context);
        return;
      }

      const context: AssertionContext = { consumedExpectedFields: new Set(), entryFilePath };
      expect(oracle.expectedEvidence).not.toBe(false);
      expect(evidence).toBeDefined();
      if (!evidence) return;
      expect(evidence.source).toBe(row.stageExpectations.extractor.source);
      expect(evidence.expression.getText()).toBe(oracle.selectedExpression);
      expect(evidence.targetType).toBeDefined();
      assertDestinationSpecificFields(evidence, oracle, context);
      if (row.stageExpectations.candidateIntegration.kind === "complete_candidate") {
        assertCandidateContractHandoff(evidence, row.stageExpectations.candidateIntegration.candidateContract);
      }
      assertAllExpectedOracleFieldsConsumed(oracle, context);
    },
  );
});
