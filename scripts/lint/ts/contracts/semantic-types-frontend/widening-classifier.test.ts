import { readFileSync } from "node:fs";
import { join } from "node:path";
import ts from "@typescript/typescript6";
import { afterAll, describe, expect, it } from "vitest";
import { RESOLVER_INVENTORY_ROWS } from "../closed-contract-widening/inventory";
import type { ResolverInventoryRow } from "../closed-contract-widening/inventory-schema";
import { classifyTargetOrigin, destinationEvidenceForExpression } from "./widening";
import { type ExtractorRowOracle, rowOracles } from "./widening-extractor-oracles.test-support";
import {
  cleanupWideningFixtureTempDirs,
  expressionByText,
  requireWideningFixtureProgramForGroup,
  wideningFixtureProgramForGroups,
} from "./widening-harness";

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
  if (!match) {
    throw new Error(
      `expected expression ${oracle.selectedExpressionOccurrence} matching ${JSON.stringify(
        oracle.selectedExpression,
      )}, found ${matches.length}`,
    );
  }
  return match;
};

const oracleForRow = (row: ResolverInventoryRow): ExtractorRowOracle => {
  const oracle = rowOracles[String(row.scenario.id)];
  if (!oracle) throw new Error(`missing extractor row oracle for ${String(row.scenario.id)}`);
  return oracle;
};

const sharedPrograms = wideningFixtureProgramForGroups(
  RESOLVER_INVENTORY_ROWS.map((row) => {
    const oracle = oracleForRow(row);
    return {
      groupId: String(row.scenario.id),
      files: oracle.sourceFiles,
      entryFilePath: oracle.entryFilePath ?? "sample.tsx",
    };
  }),
);

describe("TargetOrigin classifier", () => {
  it("does not keep broad trusted fallbacks in classifier internals", () => {
    const source = readFileSync(
      join(process.cwd(), "scripts/lint/ts/contracts/semantic-types-frontend/widening-classifier.ts"),
      "utf8",
    );

    // regex: justified - asserts a stable source or runtime contract in a test
    expect(source).not.toMatch(/return TRUSTED_ALIAS;\n};/);
    // regex: justified - asserts a stable source or runtime contract in a test
    expect(source).not.toMatch(/return TRUSTED_DIRECT;\n};/);
    // regex: justified - asserts a stable source or runtime contract in a test
    expect(source).not.toMatch(/\?\?\s*TRUSTED_/);
    // regex: justified - asserts a stable source or runtime contract in a test
    expect(source).not.toMatch(/ts\.is(?:Interface|Class)Declaration\([^)]*\)\)\s*return\s+TRUSTED_/);
  });

  it.each(RESOLVER_INVENTORY_ROWS.map((row) => [row.scenario.id, row] as const))(
    "consumes stageExpectations.classifier for %s",
    (_id, row) => {
      const oracle = oracleForRow(row);
      const { checker, program, sourceFile } = requireWideningFixtureProgramForGroup(
        sharedPrograms,
        String(row.scenario.id),
      );
      const expression = expressionByOracle(sourceFile, oracle);
      const evidence = destinationEvidenceForExpression(expression, { checker, program });

      if (row.stageExpectations.classifier.kind === "not_applicable") {
        expect(evidence).toBeUndefined();
        expect(row.stageExpectations.classifier.reason).toBe("out_of_scope");
        return;
      }

      expect(evidence).toBeDefined();
      if (!evidence) return;

      const actual = classifyTargetOrigin(evidence, { checker, program });
      const expectation = row.stageExpectations.classifier;
      expect(actual.kind).toBe(expectation.kind === "trusted_origin" ? "trusted" : "rejected");
      if (actual.kind === "trusted" && expectation.kind === "trusted_origin") {
        expect(actual.origin).toBe(expectation.origin);
      } else if (actual.kind === "rejected" && expectation.kind === "rejected") {
        expect(actual.reason).toBe(expectation.reason);
      }
    },
  );
});
