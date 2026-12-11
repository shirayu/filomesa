import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { isRegisteredDoubleAssertion, validateDoubleAssertionSites } from "../cast_policy/double_assertion_policy";
import { scanTypeScriptDoubleAssertions } from "./double_assertions";
import { createTypeScriptProgramScan } from "./typescript";

const roots: string[] = [];

const createRoot = (source: string, relativePath = "scripts/fixture.ts"): string => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "typescript-double-assertion-"));
  roots.push(root);
  const file = path.join(root, relativePath);
  fs.mkdirSync(path.dirname(file), { recursive: true });
  fs.writeFileSync(file, source);
  return root;
};

const writeSemanticArtifact = (root: string, typescriptTypes: readonly string[]): void => {
  const directory = path.join(root, "config/schema");
  fs.mkdirSync(directory, { recursive: true });
  fs.writeFileSync(
    path.join(directory, "semantic-types.gen.json"),
    JSON.stringify({ frontend_brands: typescriptTypes.map((typescript_type) => ({ typescript_type })) }),
  );
};

afterEach(() => {
  for (const root of roots.splice(0)) fs.rmSync(root, { recursive: true, force: true });
});

describe("TypeScript double assertion detector", () => {
  it("detects one outer assertion and ignores the inner unknown assertion", () => {
    const root = createRoot("declare const value: string; export const result = value as unknown as number;\n");
    expect(scanTypeScriptDoubleAssertions(root, ["scripts"]).sites).toMatchObject([
      {
        column: 52,
        enclosingDeclaration: "result",
        innerTarget: "unknown",
        line: 1,
        path: "scripts/fixture.ts",
        symbol: "result",
        target: "number",
      },
    ]);
  });

  it("unwraps parenthesized inner assertions", () => {
    const root = createRoot("declare const value: string; export const result = (value as unknown) as number;\n");
    expect(scanTypeScriptDoubleAssertions(root, ["scripts"]).sites).toHaveLength(1);
  });

  it("unwraps parenthesized unknown type nodes", () => {
    const root = createRoot("declare const value: string; export const result = value as (unknown) as number;\n");
    expect(scanTypeScriptDoubleAssertions(root, ["scripts"]).sites).toMatchObject([
      { innerTarget: "unknown", target: "number" },
    ]);
  });

  it("does not report comments, strings, or angle-bracket assertions", () => {
    const root = createRoot(
      "// value as unknown as number\nconst text = 'value as unknown as number';\ndeclare const value: string;\nexport const result = <number>(<unknown>value);\n",
    );
    expect(scanTypeScriptDoubleAssertions(root, ["scripts"]).sites).toEqual([]);
  });

  it("does not treat a compiler API import as an exemption", () => {
    const root = createRoot(
      "import ts from 'typescript';\ndeclare const value: unknown;\nexport const result = value as unknown as number;\nvoid ts.SyntaxKind;\n",
    );
    const scan = scanTypeScriptDoubleAssertions(root, ["scripts"]);
    const [site] = scan.sites;
    expect(site).toBeDefined();
    if (!site) return;
    expect(isRegisteredDoubleAssertion(site, scan, root)).toBe(false);
    expect(validateDoubleAssertionSites(scan, root)).toHaveLength(1);
  });

  it("reuses a shared TypeScript program scan", () => {
    const root = createRoot("declare const value: string; export const result = value as unknown as number;\n");
    const programScan = createTypeScriptProgramScan(root, ["scripts"]);
    const scan = scanTypeScriptDoubleAssertions(root, ["scripts"], programScan);

    expect(scan.program).toBe(programScan.program);
    expect(scan.checker).toBe(programScan.checker);
  });

  it("allows only the exact registered symbols", () => {
    const root = createRoot(
      "declare const value: unknown;\nexport const getTokenAtPosition = value as unknown as number;\nexport const otherHelper = value as unknown as number;\n",
      "scripts/lint/ts/contracts/semantic-types-frontend/shared.ts",
    );
    const scan = scanTypeScriptDoubleAssertions(root, ["scripts"]);
    expect(scan.sites.map((site) => isRegisteredDoubleAssertion(site, scan, root))).toEqual([true, false]);
  });

  it("rejects a same-named nested declaration", () => {
    const root = createRoot(
      "declare const value: unknown;\n" +
        "export const getTokenAtPosition = value as unknown as number;\n" +
        "export const wrapper = (() => { function getTokenAtPosition() { return value as unknown as number; } return getTokenAtPosition; })();\n",
      "scripts/lint/ts/contracts/semantic-types-frontend/shared.ts",
    );
    const scan = scanTypeScriptDoubleAssertions(root, ["scripts"]);
    expect(scan.sites.map((site) => isRegisteredDoubleAssertion(site, scan, root))).toEqual([true, false]);
  });

  it("rejects the same helper name in another source file", () => {
    const root = createRoot(
      "declare const value: unknown; export const getTokenAtPosition = value as unknown as number;\n",
      "scripts/other.ts",
    );
    const registeredFile = path.join(root, "scripts/lint/ts/contracts/semantic-types-frontend/shared.ts");
    fs.mkdirSync(path.dirname(registeredFile), { recursive: true });
    fs.writeFileSync(registeredFile, "declare const value: unknown;\n");
    const scan = scanTypeScriptDoubleAssertions(root, ["scripts"]);
    const [site] = scan.sites;
    expect(site).toBeDefined();
    if (!site) return;
    expect(isRegisteredDoubleAssertion(site, scan, root)).toBe(false);
  });

  it("resolves generated constructor registrations to top-level symbols", () => {
    const root = createRoot(
      "declare const value: unknown;\n" +
        "export const trustedSessionId = value as unknown as SessionId;\n" +
        "export const unrelated = value as unknown as SessionId;\n",
      "frontend/src/types/semantic-types.gen.ts",
    );
    writeSemanticArtifact(root, ["SessionId"]);
    const scan = scanTypeScriptDoubleAssertions(root, ["frontend/src"]);
    expect(scan.sites.map((site) => [site.symbol, isRegisteredDoubleAssertion(site, scan, root)])).toEqual([
      ["trustedSessionId", true],
      ["unrelated", false],
    ]);
  });
});
