import ts from "@typescript/typescript6";
import { afterAll, describe, expect, it } from "vitest";
import { RESOLVER_INVENTORY_ROWS } from "../closed-contract-widening/inventory";
import type { ResolverInventoryRow } from "../closed-contract-widening/inventory-schema";
import {
  type ExpressionWideningCandidate,
  expressionWideningAnalysisForExpression,
  scanExpressionWideningCandidates,
} from "./widening";
import {
  type ContractSourceRegistry,
  contractSourceRegistryForProgram,
  type WideningFactsResult,
  wideningFactsForCandidate,
  wideningFactsForExpressionAnalysis,
} from "./widening-facts";
import { generatedExportSymbol } from "./widening-facts-generated-oracles.test-support";
import {
  FACTS_EXPECTED_ORACLE_IDS,
  type FactsTargetPayloadSource,
  factsExpectationForRow,
  factsOracleForRow,
} from "./widening-facts-oracles.test-support";
import {
  cleanupWideningFixtureTempDirs,
  requireWideningFixtureProgramForGroup,
  type WideningFixtureProgram,
  wideningFixtureProgramConstructionCountForCurrentTestFile,
  wideningFixtureProgramForGroups,
  wideningFixtureProgramFromFiles,
} from "./widening-harness";

afterAll(cleanupWideningFixtureTempDirs);

const expressionByOracle = (sourceFile: ts.SourceFile, row: ResolverInventoryRow): ts.Expression => {
  const oracle = factsOracleForRow(row);
  const matches: ts.Expression[] = [];
  const visit = (node: ts.Node): void => {
    const declarationName =
      ts.isIdentifier(node) &&
      (ts.isVariableDeclaration(node.parent) || ts.isFunctionDeclaration(node.parent) || ts.isParameter(node.parent)) &&
      node.parent.name === node;
    if (ts.isExpression(node) && !declarationName && node.getText() === oracle.selectedExpression) matches.push(node);
    ts.forEachChild(node, visit);
  };
  visit(sourceFile);
  const expression = matches[oracle.selectedExpressionOccurrence ?? 0];
  if (!expression) throw new Error(`missing facts expression for ${String(row.scenario.id)}`);
  return expression;
};

const CONTRACT_SOURCE_PATHS = [
  "types/api/contracts.gen.ts",
  "types/workflow/contracts.gen.ts",
  "types/semantic-types.gen.ts",
] as const;

const factsFixturePrograms = wideningFixtureProgramForGroups(
  RESOLVER_INVENTORY_ROWS.map((row) => {
    const oracle = factsOracleForRow(row);
    return {
      groupId: String(row.scenario.id),
      files: oracle.sourceFiles,
      entryFilePath: oracle.entryFilePath ?? "sample.tsx",
    };
  }),
);
const factsFixtureProgramConstructionCount = wideningFixtureProgramConstructionCountForCurrentTestFile();

const contractSourceFilesForGroup = (
  group: ReturnType<typeof requireWideningFixtureProgramForGroup>,
): readonly ts.SourceFile[] =>
  CONTRACT_SOURCE_PATHS.flatMap((relativePath) => {
    const sourceFile = group.sourceFilesByPath.get(relativePath);
    return sourceFile ? [sourceFile] : [];
  });

const requiredFixtureSourceFile = (fixture: WideningFixtureProgram, relativePath: string): ts.SourceFile => {
  const sourceFile = fixture.sourceFilesByPath.get(relativePath);
  if (!sourceFile) throw new Error(`missing fixture source file: ${relativePath}`);
  return sourceFile;
};

/** Runs analysis + facts resolution for one fixture/expression pair, threading checker/program once. */
const analysisAndFactsForFixture = (
  fixture: WideningFixtureProgram,
  expression: ts.Expression,
  sourceFiles: readonly ts.SourceFile[] = fixture.program.getSourceFiles(),
) => {
  const context = { checker: fixture.checker, program: fixture.program };
  const analysis = expressionWideningAnalysisForExpression(expression, context);
  const registry = contractSourceRegistryForProgram(fixture.program, fixture.checker, sourceFiles);
  const facts = wideningFactsForExpressionAnalysis(analysis, { ...context, registry });
  return { analysis, facts, registry };
};

const factsForRow = (row: ResolverInventoryRow) => {
  const fixture = requireWideningFixtureProgramForGroup(factsFixturePrograms, String(row.scenario.id));
  const expression = expressionByOracle(fixture.sourceFile, row);
  const { analysis, facts, registry } = analysisAndFactsForFixture(
    fixture,
    expression,
    contractSourceFilesForGroup(fixture),
  );
  return { analysis, facts, fixture, expression, registry };
};

const factsForIndependentRow = (row: ResolverInventoryRow) => {
  const oracle = factsOracleForRow(row);
  const fixture = wideningFixtureProgramFromFiles(oracle.sourceFiles, oracle.entryFilePath ?? "sample.tsx");
  const expression = expressionByOracle(fixture.sourceFile, row);
  const { analysis, facts, registry } = analysisAndFactsForFixture(fixture, expression);
  return { analysis, facts, fixture, expression, registry };
};

const targetTypeFromCandidate = (
  candidate: ExpressionWideningCandidate,
  checker: ts.TypeChecker,
  payloadSource: FactsTargetPayloadSource,
): ts.Type => {
  switch (payloadSource) {
    case "candidate_target_type":
      return candidate.target.type;
    case "candidate_target_element_type": {
      if (
        candidate.target.source !== "spread_to_rest_argument" ||
        (!checker.isArrayType(candidate.target.type) && !checker.isTupleType(candidate.target.type))
      ) {
        throw new Error("element target payload requires a spread-to-rest container candidate");
      }
      const elementType = checker.getTypeArguments(candidate.target.type as ts.TypeReference)[0];
      if (!elementType) throw new Error("spread-to-rest candidate target element type is missing");
      return elementType;
    }
  }
};

const expectRegisteredSourceIdentity = (
  facts: WideningFactsResult,
  registry: ContractSourceRegistry,
  expectedKind: "closed_contract" | "semantic_brand",
  expectedName: string,
  expectedTypeSymbol: ts.Symbol,
  expectedRuntimeSymbol?: ts.Symbol,
): void => {
  expect(facts.kind).toBe("facts");
  if (facts.kind !== "facts") return;
  const registeredSource = [...registry.closedContracts, ...registry.semanticBrands].find(
    (source) => source.kind === expectedKind && source.name === expectedName,
  );
  expect(registeredSource, `${expectedName} registered source`).toBeDefined();
  expect(facts.source.kind).toBe(expectedKind);
  expect(facts.source.name).toBe(expectedName);
  expect(facts.source).toBe(registeredSource);
  expect(facts.source.typeSymbol).toBe(expectedTypeSymbol);
  if (expectedRuntimeSymbol) {
    expect(facts.source.kind).toBe("closed_contract");
    if (facts.source.kind === "closed_contract") expect(facts.source.runtimeSymbol).toBe(expectedRuntimeSymbol);
  }
};

describe("closed contract widening facts", () => {
  it("builds one fixture Program for the complete facts inventory", () => {
    expect(factsFixtureProgramConstructionCount).toBe(1);
  });

  it("has an explicit identity oracle for every facts-expected row", () => {
    const expected = RESOLVER_INVENTORY_ROWS.filter((row) => row.stageExpectations.facts.kind === "facts_expected")
      .map((row) => String(row.scenario.id))
      .sort();
    expect(FACTS_EXPECTED_ORACLE_IDS).toEqual(expected);
  });

  it.each(RESOLVER_INVENTORY_ROWS.map((row) => [String(row.scenario.id), row] as const))(
    "consumes stageExpectations.facts for %s",
    (_id, row) => {
      const { analysis, facts, fixture, expression, registry } = factsForRow(row);
      const expectation = row.stageExpectations.facts;
      if (expectation.kind === "facts_expected") {
        const identityOracle = factsExpectationForRow(row);
        expect(analysis.kind).toBe("candidate");
        expect(facts.kind).toBe("facts");
        if (facts.kind !== "facts") return;
        expect({
          kind: "facts_expected",
          sourceContract: facts.source.kind,
          target: facts.target.category,
        }).toEqual(expectation);
        expect(facts).toMatchObject({
          source: { kind: expectation.sourceContract },
          target: { category: expectation.target },
        });
        if (analysis.kind !== "candidate") return;
        expectRegisteredSourceIdentity(
          facts,
          registry,
          identityOracle.sourceKind,
          identityOracle.sourceName,
          generatedExportSymbol(
            requiredFixtureSourceFile(fixture, "types/api/contracts.gen.ts"),
            fixture.checker,
            identityOracle.sourceName,
          ),
        );
        expect(facts.target.kind).toBe(identityOracle.targetKind);
        expect(facts.target.type).toBe(
          targetTypeFromCandidate(analysis.candidate, fixture.checker, identityOracle.targetPayloadSource),
        );
        if (row.stageExpectations.candidateIntegration.kind === "metadata_unavailable_candidate") {
          expect(analysis.candidate.boundaryMetadata).toMatchObject({ kind: "unavailable" });
        }
        const scanned = scanExpressionWideningCandidates(fixture.sourceFile, {
          checker: fixture.checker,
          program: fixture.program,
        }).find((candidate) => candidate.expression === expression);
        expect(scanned).toBeDefined();
        expect(scanned?.target.type).toBe(analysis.candidate.target.type);
        return;
      }
      if (expectation.reason === "out_of_scope") {
        expect(row.stageExpectations.extractor).toEqual({ kind: "no_evidence_expected", reason: "out_of_scope" });
        expect(analysis.kind).toBe("none");
        expect(facts).toEqual({ kind: "no_facts", reason: "no_candidate" });
        return;
      }
      expect(facts).toEqual({ kind: "no_facts", reason: expectation.reason });
    },
  );

  it("does not repair missing or cross-program candidate identity from the surrounding AST", () => {
    // Builds two independent ts.Program instances (see factsForIndependentRow); under full-suite
    // parallel load, ts.createProgram's compiler-host construction can exceed the default 5s budget.
    const row = RESOLVER_INVENTORY_ROWS.find((item) => item.scenario.id === "direct-variable-initializer");
    if (!row) throw new Error("missing direct-variable-initializer row");
    const first = factsForIndependentRow(row);
    const second = factsForIndependentRow(row);
    expect(first.analysis.kind).toBe("candidate");
    expect(second.analysis.kind).toBe("candidate");
    if (first.analysis.kind !== "candidate" || second.analysis.kind !== "candidate") return;
    const context = {
      checker: first.fixture.checker,
      program: first.fixture.program,
      registry: contractSourceRegistryForProgram(first.fixture.program, first.fixture.checker),
    };
    const missingExpression = {
      ...first.analysis.candidate,
      expression: undefined,
    };
    const detachedExpression = {
      ...first.analysis.candidate,
      expression: second.analysis.candidate.expression,
    };

    expect(wideningFactsForCandidate(missingExpression, context)).toEqual({
      kind: "no_facts",
      reason: "incomplete_candidate",
    });
    expect(wideningFactsForCandidate({ ...first.analysis.candidate, label: "selected elsewhere" }, context)).toEqual({
      kind: "no_facts",
      reason: "incomplete_candidate",
    });
    expect(
      wideningFactsForCandidate(
        {
          ...first.analysis.candidate,
          target: { ...first.analysis.candidate.target, type: undefined },
        },
        context,
      ),
    ).toEqual({ kind: "no_facts", reason: "incomplete_candidate" });
    expect(
      wideningFactsForCandidate(
        {
          ...first.analysis.candidate,
          boundaryMetadata: undefined,
          target: { ...first.analysis.candidate.target, typeNode: undefined },
        },
        context,
      ),
    ).toEqual({ kind: "no_facts", reason: "incomplete_candidate" });
    expect(wideningFactsForCandidate(detachedExpression, context)).toEqual({
      kind: "no_facts",
      reason: "source_not_contract",
    });
    expect(
      wideningFactsForCandidate(
        {
          ...first.analysis.candidate,
          target: { ...first.analysis.candidate.target, type: first.fixture.checker.getNumberType() },
        },
        context,
      ),
    ).toEqual({ kind: "no_facts", reason: "target_not_primitive" });
  }, 15000);
});
