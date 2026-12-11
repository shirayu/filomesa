import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import { afterAll, describe, expect, it } from "vitest";
import { RESOLVER_INVENTORY_ROWS } from "../closed-contract-widening/inventory";
import type {
  ExactBoundaryShape,
  ResolverInventoryRow,
  SupportedCandidateContract,
} from "../closed-contract-widening/inventory-schema";
import {
  type BoundaryRegistry,
  boundaryRegistryMatchForCandidate,
  type DestinationEvidence,
  destinationEvidenceForExpression,
  type ExpressionWideningCandidate,
  expressionWideningAnalysisForExpression,
  type ResolvedBoundarySelector,
} from "./widening";
import { type ExtractorRowOracle, rowOracles } from "./widening-extractor-oracles.test-support";
import {
  cleanupWideningFixtureTempDirs,
  expressionByText,
  wideningFixtureProgramForGroups,
  wideningFixtureProgramFromFiles,
} from "./widening-harness";

afterAll(cleanupWideningFixtureTempDirs);

describe("boundary matcher module purity", () => {
  it("imports only its own type-level candidate contract, never filesystem/config/exemption/Issue modules", () => {
    const source = fs.readFileSync(path.join(__dirname, "widening-boundary.ts"), "utf8");
    const sourceFile = ts.createSourceFile("widening-boundary.ts", source, ts.ScriptTarget.Latest, true);
    const importModules = sourceFile.statements
      .filter((statement): statement is ts.ImportDeclaration => ts.isImportDeclaration(statement))
      .map((statement) => (statement.moduleSpecifier as ts.StringLiteral).text);
    expect(importModules.sort()).toEqual(["./widening", "@typescript/typescript6"]);
    const forbiddenTokens = ["node:fs", "node:path", "lint-runner", "config", "exemption", "Issue"];
    for (const token of forbiddenTokens) {
      expect(source.includes(token)).toBe(false);
    }
  });
});

const EXACT_METADATA_FIELDS = {
  exact_call_parameter: ["boundaryMetadata.exact", "boundaryMetadata.metadata.parameterDeclaration"],
  exact_object_property: ["boundaryMetadata.exact", "boundaryMetadata.metadata.propertyDeclaration"],
  exact_jsx_prop: [
    "boundaryMetadata.exact",
    "boundaryMetadata.metadata.propDeclaration",
    "boundaryMetadata.metadata.componentDeclaration",
  ],
} as const satisfies Record<ExactBoundaryShape, readonly string[]>;

const expressionByOracle = (sourceFile: ts.SourceFile, oracle: ExtractorRowOracle): ts.Expression => {
  if (oracle.selectedExpressionOccurrence === undefined) return expressionByText(sourceFile, oracle.selectedExpression);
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
  const expression = matches[oracle.selectedExpressionOccurrence];
  if (!expression) throw new Error(`missing boundary expression ${oracle.selectedExpression}`);
  return expression;
};

const boundaryRowPrograms = wideningFixtureProgramForGroups(
  RESOLVER_INVENTORY_ROWS.map((row) => {
    const oracle = rowOracles[String(row.scenario.id)];
    if (!oracle) throw new Error(`missing boundary row oracle for ${String(row.scenario.id)}`);
    return {
      groupId: String(row.scenario.id),
      files: oracle.sourceFiles,
      entryFilePath: oracle.entryFilePath ?? "sample.tsx",
    };
  }),
);

const candidateFixtureForRow = (row: ResolverInventoryRow) => {
  const oracle = rowOracles[String(row.scenario.id)];
  if (!oracle) throw new Error(`missing boundary row oracle for ${String(row.scenario.id)}`);
  const shared = boundaryRowPrograms.get(String(row.scenario.id));
  if (!shared) throw new Error(`missing shared program for ${String(row.scenario.id)}`);
  const expression = expressionByOracle(shared.sourceFile, oracle);
  const evidence = destinationEvidenceForExpression(expression, { checker: shared.checker, program: shared.program });
  const analysis = expressionWideningAnalysisForExpression(expression, {
    checker: shared.checker,
    program: shared.program,
  });
  return { analysis, evidence };
};

const selectorFromEvidence = (evidence: DestinationEvidence): ResolvedBoundarySelector => {
  if (evidence.source === "call_argument" && evidence.parameterSlot.kind === "exact_parameter_slot") {
    return {
      kind: "function_parameter",
      parameterDeclaration: evidence.parameterSlot.parameterDeclaration,
    };
  }
  if (evidence.source === "object_property" && evidence.propertySlot.kind === "exact_object_property_slot") {
    return {
      kind: "object_property",
      propertyDeclaration: evidence.propertySlot.propertyDeclaration,
    };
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

const expectedBoundaryKind = (
  shape: ExactBoundaryShape,
): Extract<
  NonNullable<ExpressionWideningCandidate["boundaryMetadata"]>,
  { readonly kind: "exact" }
>["metadata"]["kind"] => {
  if (shape === "exact_call_parameter") return "call_parameter";
  if (shape === "exact_object_property") return "object_property";
  return "jsx_prop";
};

const expectExactContractConsumed = (contract: SupportedCandidateContract, boundary: ExactBoundaryShape): void => {
  expect(contract.boundary).toBe(boundary);
  const actualFields = contract.requiredCandidateFields.filter((field) => field.startsWith("boundaryMetadata."));
  expect([...actualFields].sort()).toEqual([...EXACT_METADATA_FIELDS[boundary]].sort());
};

describe("exact boundary registry matcher", () => {
  it.each(RESOLVER_INVENTORY_ROWS.map((row) => [String(row.scenario.id), row] as const))(
    "consumes exact metadata and candidate contracts for %s",
    (_id, row) => {
      const { analysis, evidence } = candidateFixtureForRow(row);
      const metadataExpectation = row.stageExpectations.metadata;

      if (metadataExpectation.kind !== "exact") {
        if (analysis.kind === "candidate") {
          expect(boundaryRegistryMatchForCandidate(analysis.candidate, { selectors: [] })).toEqual({
            kind: "not_registered_boundary",
            reason:
              analysis.candidate.boundaryMetadata?.kind === "unavailable"
                ? "metadata_unavailable"
                : "missing_exact_metadata",
          });
        } else {
          expect(row.stageExpectations.candidateIntegration.kind).toBe("no_candidate");
        }
        return;
      }

      expect(row.expectation.kind).toBe("supported_candidate");
      expect(row.stageExpectations.candidateIntegration.kind).toBe("complete_candidate");
      expect(analysis.kind).toBe("candidate");
      expect(evidence).toBeDefined();
      if (row.expectation.kind !== "supported_candidate" || analysis.kind !== "candidate" || !evidence) return;
      expectExactContractConsumed(row.expectation.candidateContract, metadataExpectation.boundary);
      expect(analysis.candidate.boundaryMetadata?.kind).toBe("exact");
      if (analysis.candidate.boundaryMetadata?.kind !== "exact") return;
      expect(analysis.candidate.boundaryMetadata.metadata.kind).toBe(
        expectedBoundaryKind(metadataExpectation.boundary),
      );
      const selector = selectorFromEvidence(evidence);
      expect(boundaryRegistryMatchForCandidate(analysis.candidate, { selectors: [selector] })).toEqual({
        kind: "registered_boundary",
        selector,
      });
    },
  );

  it.each([
    {
      name: "function parameter",
      source:
        "declare const selected: string; declare function accept(registered: string, sibling: string): void; accept(selected, selected);",
      registeredOccurrence: 0,
      siblingOccurrence: 1,
    },
    {
      name: "object property",
      source: [
        "declare const selected: string;",
        "interface Input { registered: string; sibling: string }",
        "declare function accept(input: Input): void;",
        "accept({ registered: selected, sibling: selected });",
      ].join("\n"),
      registeredOccurrence: 0,
      siblingOccurrence: 1,
    },
    {
      name: "JSX prop",
      source: [
        "declare namespace JSX { interface Element {} interface IntrinsicElements {} }",
        "declare const selected: string;",
        "interface Props { registered: string; sibling: string }",
        "declare function Component(props: Props): JSX.Element;",
        "<Component registered={selected} sibling={selected} />;",
      ].join("\n"),
      registeredOccurrence: 0,
      siblingOccurrence: 1,
    },
  ])("matches only the registered $name sibling", ({ source, registeredOccurrence, siblingOccurrence }) => {
    const fixture = wideningFixtureProgramFromFiles([{ path: "sample.tsx", source }], "sample.tsx");
    const selected: ts.Expression[] = [];
    const visit = (node: ts.Node): void => {
      const declarationName =
        ts.isIdentifier(node) &&
        (ts.isVariableDeclaration(node.parent) ||
          ts.isFunctionDeclaration(node.parent) ||
          ts.isParameter(node.parent)) &&
        node.parent.name === node;
      if (ts.isExpression(node) && node.getText() === "selected" && !declarationName) selected.push(node);
      ts.forEachChild(node, visit);
    };
    visit(fixture.sourceFile);
    const registered = expressionWideningAnalysisForExpression(selected[registeredOccurrence]!, {
      checker: fixture.checker,
      program: fixture.program,
    });
    const sibling = expressionWideningAnalysisForExpression(selected[siblingOccurrence]!, {
      checker: fixture.checker,
      program: fixture.program,
    });
    expect(registered.kind).toBe("candidate");
    expect(sibling.kind).toBe("candidate");
    if (registered.kind !== "candidate" || sibling.kind !== "candidate") return;
    const registeredEvidence = destinationEvidenceForExpression(registered.candidate.expression, {
      checker: fixture.checker,
      program: fixture.program,
    });
    if (!registeredEvidence) throw new Error("registered sibling evidence is missing");
    const selector = selectorFromEvidence(registeredEvidence);
    const registry: BoundaryRegistry = { selectors: [selector] };
    expect(boundaryRegistryMatchForCandidate(registered.candidate, registry).kind).toBe("registered_boundary");
    expect(boundaryRegistryMatchForCandidate(sibling.candidate, registry)).toEqual({
      kind: "not_registered_boundary",
      reason: "selector_not_registered",
    });
  });

  it("rejects a same-text sibling declaration in the same Program", () => {
    const fixture = wideningFixtureProgramFromFiles(
      [
        {
          path: "sample.tsx",
          source: [
            "declare const firstSelected: string;",
            "declare const secondSelected: string;",
            "declare function first(value: string): void;",
            "declare function second(value: string): void;",
            "first(firstSelected);",
            "second(secondSelected);",
          ].join("\n"),
        },
      ],
      "sample.tsx",
    );
    const registered = expressionWideningAnalysisForExpression(expressionByText(fixture.sourceFile, "firstSelected"), {
      checker: fixture.checker,
      program: fixture.program,
    });
    const sibling = expressionWideningAnalysisForExpression(expressionByText(fixture.sourceFile, "secondSelected"), {
      checker: fixture.checker,
      program: fixture.program,
    });
    expect(registered.kind).toBe("candidate");
    expect(sibling.kind).toBe("candidate");
    if (registered.kind !== "candidate" || sibling.kind !== "candidate") return;
    const registeredMetadata = registered.candidate.boundaryMetadata;
    const siblingMetadata = sibling.candidate.boundaryMetadata;
    expect(registeredMetadata?.kind).toBe("exact");
    expect(siblingMetadata?.kind).toBe("exact");
    if (
      registeredMetadata?.kind !== "exact" ||
      registeredMetadata.metadata.kind !== "call_parameter" ||
      siblingMetadata?.kind !== "exact" ||
      siblingMetadata.metadata.kind !== "call_parameter"
    ) {
      return;
    }
    expect(registeredMetadata.metadata.parameterDeclaration.getText()).toBe(
      siblingMetadata.metadata.parameterDeclaration.getText(),
    );
    expect(registeredMetadata.metadata.parameterDeclaration.getSourceFile()).toBe(
      siblingMetadata.metadata.parameterDeclaration.getSourceFile(),
    );
    expect(registeredMetadata.metadata.parameterDeclaration).not.toBe(siblingMetadata.metadata.parameterDeclaration);
    const registry: BoundaryRegistry = {
      selectors: [
        {
          kind: "function_parameter",
          parameterDeclaration: registeredMetadata.metadata.parameterDeclaration,
        },
      ],
    };
    expect(boundaryRegistryMatchForCandidate(registered.candidate, registry).kind).toBe("registered_boundary");
    expect(boundaryRegistryMatchForCandidate(sibling.candidate, registry)).toEqual({
      kind: "not_registered_boundary",
      reason: "selector_not_registered",
    });
  });

  it("rejects raw syntax, unavailable metadata, selector-kind drift, and detached declaration identity", () => {
    const source = "declare const selected: string; declare function accept(value: string): void; accept(selected);";
    const first = wideningFixtureProgramFromFiles([{ path: "same.tsx", source }], "same.tsx");
    const second = wideningFixtureProgramFromFiles([{ path: "same.tsx", source }], "same.tsx");
    const firstExpression = expressionByText(first.sourceFile, "selected");
    const secondExpression = expressionByText(second.sourceFile, "selected");
    const firstAnalysis = expressionWideningAnalysisForExpression(firstExpression, {
      checker: first.checker,
      program: first.program,
    });
    const secondEvidence = destinationEvidenceForExpression(secondExpression, {
      checker: second.checker,
      program: second.program,
    });
    expect(firstAnalysis.kind).toBe("candidate");
    expect(secondEvidence).toBeDefined();
    if (firstAnalysis.kind !== "candidate" || !secondEvidence) return;
    const detachedSelector = selectorFromEvidence(secondEvidence);
    expect(boundaryRegistryMatchForCandidate(firstAnalysis.candidate, { selectors: [detachedSelector] })).toEqual({
      kind: "not_registered_boundary",
      reason: "selector_not_registered",
    });

    const exact = firstAnalysis.candidate.boundaryMetadata;
    expect(exact?.kind).toBe("exact");
    if (exact?.kind !== "exact" || exact.metadata.kind !== "call_parameter") return;
    const wrongKind = {
      kind: "object_property",
      propertyDeclaration: exact.metadata.parameterDeclaration,
    } as const satisfies ResolvedBoundarySelector;
    expect(boundaryRegistryMatchForCandidate(firstAnalysis.candidate, { selectors: [wrongKind] }).kind).toBe(
      "not_registered_boundary",
    );
    expect(
      boundaryRegistryMatchForCandidate(
        { ...firstAnalysis.candidate, boundaryMetadata: undefined, boundary: exact.metadata },
        { selectors: [{ kind: "function_parameter", parameterDeclaration: exact.metadata.parameterDeclaration }] },
      ),
    ).toEqual({ kind: "not_registered_boundary", reason: "missing_exact_metadata" });
    expect(
      boundaryRegistryMatchForCandidate(
        { ...firstAnalysis.candidate, boundaryMetadata: { kind: "unavailable", reason: "ambiguous_overload" } },
        { selectors: [{ kind: "function_parameter", parameterDeclaration: exact.metadata.parameterDeclaration }] },
      ),
    ).toEqual({ kind: "not_registered_boundary", reason: "metadata_unavailable" });
  });
});
