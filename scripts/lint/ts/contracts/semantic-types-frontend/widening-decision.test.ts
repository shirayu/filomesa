import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import { afterAll, describe, expect, it } from "vitest";
import type { Issue } from "../../../../lib/lint-runner";
import { RESOLVER_INVENTORY_ROWS } from "../closed-contract-widening/inventory";
import type { ResolverInventoryRow } from "../closed-contract-widening/inventory-schema";
import { checkFrontendUsage } from "./check-semantic-types-frontend";
import { withFrontendProgramConstructionCounter } from "./frontend-program-factory";
import { setupTestRoot, teardownTestRoot } from "./test-helpers";
import {
  boundaryRegistryMatchForCandidate,
  contractSourceRegistryForProgram,
  type DestinationEvidence,
  destinationEvidenceForExpression,
  expressionWideningAnalysisForExpression,
  type ResolvedBoundarySelector,
  wideningFactsForExpressionAnalysis,
} from "./widening";
import { wideningDecisionForCandidate } from "./widening-decision";
import { DECISION_ISSUE_POSITIONS } from "./widening-decision-oracles.test-support";
import { factsOracleForRow } from "./widening-facts-oracles.test-support";
import {
  cleanupWideningFixtureTempDirs,
  requireWideningFixtureProgramForGroup,
  wideningFixtureProgramConstructionCountForCurrentTestFile,
  wideningFixtureProgramForGroups,
} from "./widening-harness";

afterAll(cleanupWideningFixtureTempDirs);

const expressionByOracle = (
  sourceFile: ts.SourceFile,
  selectedExpression: string,
  occurrence: number,
): ts.Expression => {
  const matches: ts.Expression[] = [];
  const visit = (node: ts.Node): void => {
    const declarationName =
      ts.isIdentifier(node) &&
      (ts.isVariableDeclaration(node.parent) || ts.isFunctionDeclaration(node.parent) || ts.isParameter(node.parent)) &&
      node.parent.name === node;
    if (ts.isExpression(node) && !declarationName && node.getText() === selectedExpression) matches.push(node);
    ts.forEachChild(node, visit);
  };
  visit(sourceFile);
  const expression = matches[occurrence];
  if (!expression) throw new Error(`missing decision expression ${selectedExpression}`);
  return expression;
};

const selectorFromEvidence = (evidence: DestinationEvidence): ResolvedBoundarySelector => {
  if (evidence.source === "call_argument" && evidence.parameterSlot.kind === "exact_parameter_slot") {
    return { kind: "function_parameter", parameterDeclaration: evidence.parameterSlot.parameterDeclaration };
  }
  if (evidence.source === "object_property" && evidence.propertySlot.kind === "exact_object_property_slot") {
    return { kind: "object_property", propertyDeclaration: evidence.propertySlot.propertyDeclaration };
  }
  if (evidence.source === "jsx_prop" && evidence.propSlot.kind === "exact_jsx_prop_slot") {
    return {
      kind: "jsx_prop",
      propDeclaration: evidence.propSlot.propDeclaration,
      componentDeclaration: evidence.propSlot.componentDeclaration,
    };
  }
  throw new Error(`evidence ${evidence.source} does not own an exact boundary selector`);
};

const CONTRACT_SOURCE_PATHS = [
  "types/api/contracts.gen.ts",
  "types/workflow/contracts.gen.ts",
  "types/semantic-types.gen.ts",
] as const;

const decisionFixturePrograms = wideningFixtureProgramForGroups(
  RESOLVER_INVENTORY_ROWS.map((row) => {
    const oracle = factsOracleForRow(row);
    return {
      groupId: String(row.scenario.id),
      files: oracle.sourceFiles,
      entryFilePath: oracle.entryFilePath ?? "sample.tsx",
    };
  }),
);
const decisionFixtureProgramConstructionCount = wideningFixtureProgramConstructionCountForCurrentTestFile();

const contractSourceFilesForGroup = (
  group: ReturnType<typeof requireWideningFixtureProgramForGroup>,
): readonly ts.SourceFile[] =>
  CONTRACT_SOURCE_PATHS.flatMap((relativePath) => {
    const sourceFile = group.sourceFilesByPath.get(relativePath);
    return sourceFile ? [sourceFile] : [];
  });

const decisionForRow = (row: ResolverInventoryRow, registerBoundary: boolean) => {
  const oracle = factsOracleForRow(row);
  const fixture = requireWideningFixtureProgramForGroup(decisionFixturePrograms, String(row.scenario.id));
  const expression = expressionByOracle(
    fixture.sourceFile,
    oracle.selectedExpression,
    oracle.selectedExpressionOccurrence ?? 0,
  );
  const analysis = expressionWideningAnalysisForExpression(expression, {
    checker: fixture.checker,
    program: fixture.program,
  });
  const registry = contractSourceRegistryForProgram(
    fixture.program,
    fixture.checker,
    contractSourceFilesForGroup(fixture),
  );
  const facts = wideningFactsForExpressionAnalysis(analysis, {
    checker: fixture.checker,
    program: fixture.program,
    registry,
  });
  const selectors: ResolvedBoundarySelector[] = [];
  if (registerBoundary && analysis.kind === "candidate") {
    const evidence = destinationEvidenceForExpression(expression, {
      checker: fixture.checker,
      program: fixture.program,
    });
    if (evidence && analysis.candidate.boundaryMetadata?.kind === "exact") {
      selectors.push(selectorFromEvidence(evidence));
    }
  }
  const boundaryMatch =
    analysis.kind === "candidate"
      ? boundaryRegistryMatchForCandidate(analysis.candidate, { selectors })
      : { kind: "not_registered_boundary" as const, reason: "missing_exact_metadata" as const };
  return { decision: wideningDecisionForCandidate(facts, boundaryMatch, false), facts, boundaryMatch };
};

const expectedDecisionForRow = (row: ResolverInventoryRow) => {
  const expectation = row.stageExpectations.decision;
  if (expectation.kind === "issue_expected") return { kind: "issue" as const, code: expectation.code };
  switch (expectation.reason) {
    case "future_or_unsupported":
    case "no_facts":
    case "out_of_scope":
      return { kind: "no_issue" as const, reason: "no_facts" as const };
    case "already_contains_source":
    case "registered_boundary":
    case "exemption":
    case "metadata_unavailable":
      return { kind: "no_issue" as const, reason: expectation.reason };
  }
};

const CCW_MESSAGE = "CCW000: closed contract widened to a raw primitive target";

const issueSortKey = (issue: Issue): string => `${issue.file}:${issue.line}:${issue.column}:${issue.message}`;

const publicIssuesForInventory = (): {
  readonly actual: Issue[];
  readonly expected: Issue[];
  readonly programConstructionCount: number;
} => {
  const root = setupTestRoot();
  try {
    const expected: Issue[] = [];
    for (const row of RESOLVER_INVENTORY_ROWS) {
      const oracle = factsOracleForRow(row);
      const groupId = String(row.scenario.id);
      for (const file of oracle.sourceFiles) {
        const absoluteFile = path.join(root, "frontend/src", groupId, file.path);
        fs.mkdirSync(path.dirname(absoluteFile), { recursive: true });
        fs.writeFileSync(absoluteFile, file.source);
      }
      const position = DECISION_ISSUE_POSITIONS[groupId];
      if (position) {
        expected.push({
          file: path.relative(
            process.cwd(),
            path.join(root, "frontend/src", groupId, oracle.entryFilePath ?? "sample.tsx"),
          ),
          line: position.line,
          column: position.column,
          message: CCW_MESSAGE,
        });
      }
    }
    fs.writeFileSync(
      path.join(root, "config/policy/closed-contract-widening.json"),
      JSON.stringify({
        schema_version: 1,
        diagnostic_codes: { CCW000: "closed contract widened to a raw primitive target" },
        boundaries: [],
        exemption_reasons: { minimum_length: 12, forbidden_terms: ["todo", "temporary"] },
      }),
    );
    const result = withFrontendProgramConstructionCounter(() => checkFrontendUsage(root));
    return {
      actual: result.value.sort((left, right) => issueSortKey(left).localeCompare(issueSortKey(right))),
      expected: expected.sort((left, right) => issueSortKey(left).localeCompare(issueSortKey(right))),
      programConstructionCount: result.count,
    };
  } finally {
    teardownTestRoot(root);
  }
};

describe("closed contract widening decision phase", () => {
  it("owns an independent public-Issue position for exactly the issue_expected row set", () => {
    const issueRowIds = RESOLVER_INVENTORY_ROWS.filter(
      (row) => row.stageExpectations.decision.kind === "issue_expected",
    )
      .map((row) => String(row.scenario.id))
      .sort();
    expect(Object.keys(DECISION_ISSUE_POSITIONS).sort()).toEqual(issueRowIds);
  });

  it("builds one fixture Program for the complete decision inventory", () => {
    expect(decisionFixtureProgramConstructionCount).toBe(1);
  });

  it.each(RESOLVER_INVENTORY_ROWS.map((row) => [String(row.scenario.id), row] as const))(
    "consumes stageExpectations.decision for %s",
    (_id, row) => {
      const { decision } = decisionForRow(row, false);
      expect(decision).toEqual(expectedDecisionForRow(row));
    },
  );

  it("matches the complete public Issue set for the shared inventory root", () => {
    const { actual, expected, programConstructionCount } = publicIssuesForInventory();
    expect(actual).toEqual(expected);
    expect(programConstructionCount).toBe(1);
  });

  it("suppresses an otherwise-emitted CCW000 once the exact boundary is registered", () => {
    const supportedRow = RESOLVER_INVENTORY_ROWS.find(
      (row) =>
        row.stageExpectations.decision.kind === "issue_expected" && row.stageExpectations.metadata.kind === "exact",
    );
    if (!supportedRow) throw new Error("expected at least one issue_expected row with an exact boundary");
    const { decision: baseline } = decisionForRow(supportedRow, false);
    expect(baseline).toEqual({ kind: "issue", code: "CCW000" });
    const { decision: registered } = decisionForRow(supportedRow, true);
    expect(registered).toEqual({ kind: "no_issue", reason: "registered_boundary" });
  });

  it("consumes the exemption only as the last step before an otherwise-emitted CCW000", () => {
    const supportedRow = RESOLVER_INVENTORY_ROWS.find(
      (row) => row.stageExpectations.decision.kind === "issue_expected",
    );
    if (!supportedRow) throw new Error("expected at least one issue_expected row");
    const { facts, boundaryMatch } = decisionForRow(supportedRow, false);
    expect(wideningDecisionForCandidate(facts, boundaryMatch, true)).toEqual({ kind: "no_issue", reason: "exemption" });
    expect(wideningDecisionForCandidate(facts, boundaryMatch, false)).toEqual({ kind: "issue", code: "CCW000" });
  });

  it("does not consume the exemption when no issue would otherwise be emitted", () => {
    const noFactsRow = RESOLVER_INVENTORY_ROWS.find(
      (row) =>
        row.stageExpectations.decision.kind === "no_issue_expected" &&
        row.stageExpectations.facts.kind === "no_facts_expected",
    );
    if (!noFactsRow) throw new Error("expected at least one no-facts row");
    const { facts, boundaryMatch } = decisionForRow(noFactsRow, false);
    expect(wideningDecisionForCandidate(facts, boundaryMatch, true)).toEqual(
      wideningDecisionForCandidate(facts, boundaryMatch, false),
    );
  });
});
