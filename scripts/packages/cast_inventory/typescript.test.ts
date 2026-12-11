import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { extractTypeScriptSites } from "./typescript";

type ExpectedCase = {
  readonly category: string;
  readonly disposition: string;
  readonly enclosingDeclaration: string;
  readonly ownerItem: string;
  readonly path: string;
  readonly target: string;
  readonly targetResolution: string;
};

const EXPECTED_CASES: readonly ExpectedCase[] = [
  {
    category: "production_narrowing",
    disposition: "forbidden",
    enclosingDeclaration: "productionResult",
    ownerItem: "TS-PROD-TOOLING",
    path: "scripts/production.ts",
    target: "string",
    targetResolution: "intrinsic",
  },
  {
    category: "production_narrowing",
    disposition: "forbidden",
    enclosingDeclaration: "angleResult",
    ownerItem: "TS-PROD-TOOLING",
    path: "scripts/production-angle.ts",
    target: "number",
    targetResolution: "intrinsic",
  },
  {
    category: "test_assertion",
    disposition: "forbidden",
    enclosingDeclaration: "testResult",
    ownerItem: "TS-OTHER-TEST",
    path: "scripts/fixture.test.ts",
    target: "string",
    targetResolution: "intrinsic",
  },
  {
    category: "generated",
    disposition: "allowed",
    enclosingDeclaration: "generatedResult",
    ownerItem: "CAST-INVENTORY",
    path: "scripts/generated.gen.ts",
    target: "string",
    targetResolution: "intrinsic",
  },
  {
    category: "external_boundary",
    disposition: "allowed",
    enclosingDeclaration: "externalResult",
    ownerItem: "CAST-INVENTORY",
    path: "scripts/external.ts",
    target: "Event",
    targetResolution: "resolved",
  },
  {
    category: "compiler_api",
    disposition: "allowed",
    enclosingDeclaration: "compilerResult",
    ownerItem: "CAST-INVENTORY",
    path: "scripts/compiler-api.ts",
    target: "unknown",
    targetResolution: "intrinsic",
  },
  {
    category: "unresolved",
    disposition: "allowed",
    enclosingDeclaration: "unresolvedResult",
    ownerItem: "CAST-INVENTORY",
    path: "scripts/unresolved.ts",
    target: "MissingTarget",
    targetResolution: "unresolved",
  },
  {
    category: "as_const",
    disposition: "allowed",
    enclosingDeclaration: "asConstResult",
    ownerItem: "CAST-INVENTORY",
    path: "scripts/as-const.ts",
    target: "const",
    targetResolution: "intrinsic",
  },
];

const MUTATED_CASE: ExpectedCase = {
  category: "production_narrowing",
  disposition: "forbidden",
  enclosingDeclaration: "mutatedProductionResult",
  ownerItem: "TS-PROD-TOOLING",
  path: "scripts/production.ts",
  target: "boolean",
  targetResolution: "intrinsic",
};

const temporaryDirectories: string[] = [];

const writeFixture = (root: string, relativePath: string, source: string): void => {
  const file = path.join(root, relativePath);
  fs.mkdirSync(path.dirname(file), { recursive: true });
  fs.writeFileSync(file, source);
};

const createFixture = (mutateProduction = false): string => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "typescript-cast-inventory-"));
  temporaryDirectories.push(root);
  writeFixture(
    root,
    "scripts/production.ts",
    `declare const productionValue: unknown;
export const productionResult = productionValue as string;
${mutateProduction ? "export const mutatedProductionResult = productionValue as boolean;" : ""}
`,
  );
  writeFixture(
    root,
    "scripts/production-angle.ts",
    `declare const angleValue: unknown;
export const angleResult = <number>angleValue;
`,
  );
  writeFixture(
    root,
    "scripts/fixture.test.ts",
    `declare const testValue: unknown;
export const testResult = testValue as string;
`,
  );
  writeFixture(
    root,
    "scripts/generated.gen.ts",
    `declare const generatedValue: unknown;
export const generatedResult = generatedValue as string;
`,
  );
  writeFixture(
    root,
    "scripts/external.ts",
    `declare const externalValue: unknown;
export const externalResult = externalValue as Event;
`,
  );
  writeFixture(
    root,
    "scripts/compiler-api.ts",
    `declare const compilerValue: unknown;
export const compilerResult = compilerValue as unknown;
const compilerApiMarker = "ts.isIdentifier";
void compilerApiMarker;
`,
  );
  writeFixture(
    root,
    "scripts/unresolved.ts",
    `declare const unresolvedValue: unknown;
export const unresolvedResult = unresolvedValue as MissingTarget;
`,
  );
  writeFixture(
    root,
    "scripts/as-const.ts",
    `export const asConstResult = { value: 1 } as const;
`,
  );
  return root;
};

const project = (rows: readonly ExpectedCase[]): string[] =>
  rows
    .map((row) =>
      [
        row.category,
        row.disposition,
        row.enclosingDeclaration,
        row.ownerItem,
        row.path,
        row.target,
        row.targetResolution,
      ].join("|"),
    )
    .sort();

const expectFixtureCoverage = (root: string, expected: readonly ExpectedCase[]): void => {
  const rows = extractTypeScriptSites(root, ["scripts"]);
  expect(project(rows)).toEqual(project(expected));
};

describe("TypeScript cast inventory extractor", () => {
  afterEach(() => {
    for (const directory of temporaryDirectories.splice(0)) {
      fs.rmSync(directory, { recursive: true, force: true });
    }
  });

  it("covers the literal syntax and classification contract", () => {
    expectFixtureCoverage(createFixture(), EXPECTED_CASES);
  });

  it("detects a production assertion added to the literal source fixture", () => {
    expectFixtureCoverage(createFixture(true), [...EXPECTED_CASES, MUTATED_CASE]);
  });

  it("rejects a source fixture with a required case removed", () => {
    const root = createFixture();
    fs.rmSync(path.join(root, "scripts/unresolved.ts"));

    expect(() => expectFixtureCoverage(root, EXPECTED_CASES)).toThrow();
  });
});
