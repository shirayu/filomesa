import ts from "@typescript/typescript6";
import { afterAll, describe, expect, it } from "vitest";
import { RESOLVER_INVENTORY_ROWS } from "../closed-contract-widening/inventory";
import type { ResolverInventoryRow } from "../closed-contract-widening/inventory-schema";
import { expressionWideningAnalysisForExpression } from "./widening";
import {
  type ContractSourceRegistry,
  contractSourceRegistryForProgram,
  wideningFactsForExpressionAnalysis,
} from "./widening-facts";
import { generatedExportSymbol } from "./widening-facts-generated-oracles.test-support";
import { factsOracleForRow } from "./widening-facts-oracles.test-support";
import {
  cleanupWideningFixtureTempDirs,
  expressionByText,
  type WideningFixtureProgram,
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

const analysisAndFactsForFixture = (fixture: WideningFixtureProgram, expression: ts.Expression) => {
  const context = { checker: fixture.checker, program: fixture.program };
  const analysis = expressionWideningAnalysisForExpression(expression, context);
  const registry = contractSourceRegistryForProgram(fixture.program, fixture.checker);
  const facts = wideningFactsForExpressionAnalysis(analysis, { ...context, registry });
  return { facts, registry };
};

const requiredFixtureSourceFile = (fixture: WideningFixtureProgram, relativePath: string): ts.SourceFile => {
  const sourceFile = fixture.sourceFilesByPath.get(relativePath);
  if (!sourceFile) throw new Error(`missing fixture source file: ${relativePath}`);
  return sourceFile;
};

const expectRegisteredSourceIdentity = (
  facts: ReturnType<typeof wideningFactsForExpressionAnalysis>,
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

describe("generated closed-contract facts fixtures", () => {
  it("detects semantic brands without loading policy configuration", () => {
    const fixture = wideningFixtureProgramFromFiles(
      [
        {
          path: "types/semantic-types.gen.ts",
          source: [
            "declare const brand: unique symbol;",
            'export type SessionId = string & { readonly [brand]: "SessionId" };',
          ].join("\n"),
        },
        {
          path: "sample.tsx",
          source:
            'import type { SessionId } from "./types/semantic-types.gen.js"; declare const selected: SessionId; const value: string = selected;',
        },
      ],
      "sample.tsx",
    );
    const row = RESOLVER_INVENTORY_ROWS.find((item) => item.scenario.id === "direct-variable-initializer");
    if (!row) throw new Error("missing direct-variable-initializer row");
    const expression = expressionByOracle(fixture.sourceFile, row);
    const { facts, registry } = analysisAndFactsForFixture(fixture, expression);
    expectRegisteredSourceIdentity(
      facts,
      registry,
      "semantic_brand",
      "SessionId",
      generatedExportSymbol(
        requiredFixtureSourceFile(fixture, "types/semantic-types.gen.ts"),
        fixture.checker,
        "SessionId",
      ),
    );
  });

  it.each(["ROLES.USER", 'ROLES["USER"]'])(
    "detects generated runtime contract member %s by registered symbol identity",
    (accessExpression) => {
      const fixture = wideningFixtureProgramFromFiles(
        [
          {
            path: "types/api/contracts.gen.ts",
            source: [
              'export const MESSAGE_ROLE = { USER: "user", ASSISTANT: "assistant" } as const;',
              "export type MessageRole = (typeof MESSAGE_ROLE)[keyof typeof MESSAGE_ROLE];",
            ].join("\n"),
          },
          {
            path: "sample.tsx",
            source: `import { MESSAGE_ROLE as ROLES } from "./types/api/contracts.gen.js"; const value: string = ${accessExpression};`,
          },
        ],
        "sample.tsx",
      );
      const expression = expressionByText(fixture.sourceFile, accessExpression);
      const { facts, registry } = analysisAndFactsForFixture(fixture, expression);
      expectRegisteredSourceIdentity(
        facts,
        registry,
        "closed_contract",
        "MessageRole",
        generatedExportSymbol(
          requiredFixtureSourceFile(fixture, "types/api/contracts.gen.ts"),
          fixture.checker,
          "MessageRole",
        ),
        generatedExportSymbol(
          requiredFixtureSourceFile(fixture, "types/api/contracts.gen.ts"),
          fixture.checker,
          "MESSAGE_ROLE",
        ),
      );
    },
  );

  it("detects a generated singleton runtime contract by registered symbol identity", () => {
    const fixture = wideningFixtureProgramFromFiles(
      [
        {
          path: "types/api/contracts.gen.ts",
          source: [
            'export const COOKIE_NAME = "cookie" as const;',
            "export type CookieName = typeof COOKIE_NAME;",
          ].join("\n"),
        },
        {
          path: "sample.tsx",
          source: 'import { COOKIE_NAME as COOKIE } from "./types/api/contracts.gen.js"; const value: string = COOKIE;',
        },
      ],
      "sample.tsx",
    );
    let expression: ts.Expression | undefined;
    const visit = (node: ts.Node): void => {
      if (ts.isVariableDeclaration(node) && node.name.getText() === "value") expression = node.initializer;
      ts.forEachChild(node, visit);
    };
    visit(fixture.sourceFile);
    if (!expression) throw new Error("missing singleton runtime contract expression");
    const { facts, registry } = analysisAndFactsForFixture(fixture, expression);
    expectRegisteredSourceIdentity(
      facts,
      registry,
      "closed_contract",
      "CookieName",
      generatedExportSymbol(
        requiredFixtureSourceFile(fixture, "types/api/contracts.gen.ts"),
        fixture.checker,
        "CookieName",
      ),
      generatedExportSymbol(
        requiredFixtureSourceFile(fixture, "types/api/contracts.gen.ts"),
        fixture.checker,
        "COOKIE_NAME",
      ),
    );
  });

  it("reports already-contained targets before primitive normalization", () => {
    const fixture = wideningFixtureProgramFromFiles(
      [
        {
          path: "types/api/contracts.gen.ts",
          source: 'export type SourceContract = "a" | "b";',
        },
        {
          path: "sample.tsx",
          source:
            'import type { SourceContract } from "./types/api/contracts.gen.js"; declare const selected: SourceContract; const value: SourceContract = selected;',
        },
      ],
      "sample.tsx",
    );
    const row = RESOLVER_INVENTORY_ROWS.find((item) => item.scenario.id === "direct-variable-initializer");
    if (!row) throw new Error("missing direct-variable-initializer row");
    const expression = expressionByOracle(fixture.sourceFile, row);
    const { facts } = analysisAndFactsForFixture(fixture, expression);
    expect(facts).toEqual({ kind: "no_facts", reason: "already_contains_source" });
  });
});
