import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import ts from "@typescript/typescript6";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { INVENTORY_PATH, runCheck } from "../../../packages/test_quality/call_index_coupling";

const EXPECTED_PRODUCTION_FILES = [
  "frontend/src/hooks/api/useApiKeys.cache-config.test.tsx",
  "frontend/src/hooks/api/useProviderStatus.test.ts",
  "frontend/src/hooks/api/useProviders.test.ts",
  "frontend/src/hooks/api/useUsers.test.ts",
  "frontend/src/hooks/api/useWorkflowPresets.test.ts",
] as const;

const EXPECTED_PRODUCTION_VIOLATIONS = new Map<string, number>();

const hasForbiddenSyntax = (source: string): boolean => {
  const sourceFile = ts.createSourceFile("checker.ts", source, ts.ScriptTarget.Latest, true);
  let forbidden = false;
  const visit = (node: ts.Node): void => {
    if (ts.isRegularExpressionLiteral(node)) forbidden = true;
    if ((ts.isCallExpression(node) || ts.isNewExpression(node)) && ts.isIdentifier(node.expression)) {
      if (node.expression.text === "RegExp") forbidden = true;
    }
    ts.forEachChild(node, visit);
  };
  visit(sourceFile);
  return forbidden;
};

describe("check-call-index-coupling", () => {
  let rootDir: string;
  const checkedPath = "frontend/src/hooks/api/checked.test.ts";

  beforeEach(() => {
    rootDir = fs.mkdtempSync(path.join(os.tmpdir(), "call-index-coupling-"));
    fs.mkdirSync(path.dirname(path.join(rootDir, INVENTORY_PATH)), { recursive: true });
    fs.mkdirSync(path.dirname(path.join(rootDir, checkedPath)), { recursive: true });
    fs.writeFileSync(path.join(rootDir, INVENTORY_PATH), JSON.stringify({ version: 1, files: [checkedPath] }));
  });

  afterEach(() => {
    fs.rmSync(rootDir, { recursive: true, force: true });
  });

  const writeChecked = (source: string): void => {
    fs.writeFileSync(path.join(rootDir, checkedPath), source);
  };

  const writeInventory = (value: unknown): void => {
    fs.writeFileSync(path.join(rootDir, INVENTORY_PATH), JSON.stringify(value));
  };

  it("detects both fixed AST violation forms", () => {
    writeChecked(`const config = useApi.mock.calls[0][0];
expect(useApi).toHaveBeenNthCalledWith(2, { enabled: true });`);

    expect(runCheck(rootDir)).toHaveLength(2);
  });

  it("does not inspect files outside the explicit inventory", () => {
    writeChecked("expect(useApi).toHaveBeenCalledWith({ enabled: true });");
    const unlistedPath = path.join(rootDir, "frontend", "src", "other.test.ts");
    fs.mkdirSync(path.dirname(unlistedPath), { recursive: true });
    fs.writeFileSync(unlistedPath, "const config = useApi.mock.calls[0][0];");

    expect(runCheck(rootDir)).toEqual([]);
  });

  it.each([
    ["wrong version", { version: 2, files: [checkedPath] }],
    ["duplicate path", { version: 1, files: [checkedPath, checkedPath] }],
    ["path outside frontend source", { version: 1, files: ["frontend/other.test.ts"] }],
    ["path traversal", { version: 1, files: ["frontend/src/../../outside.test.ts"] }],
  ])("fails closed for an inventory with %s", (_description, inventory) => {
    writeInventory(inventory);

    expect(runCheck(rootDir)).toHaveLength(1);
  });

  it("fails closed before scanning when an inventory file is missing", () => {
    writeInventory({ version: 1, files: [checkedPath, "frontend/src/hooks/api/missing.test.ts"] });
    writeChecked("const config = useApi.mock.calls[0][0];");

    const issues = runCheck(rootDir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("file is missing");
  });

  it("parses TypeScript angle-bracket assertions and TSX independently", () => {
    writeChecked(`const raw = <string>"value";
const config = useApi.mock.calls[0][0];`);
    const tsxPath = "frontend/src/hooks/api/checked.test.tsx";
    fs.writeFileSync(path.join(rootDir, INVENTORY_PATH), JSON.stringify({ version: 1, files: [tsxPath] }));
    fs.writeFileSync(
      path.join(rootDir, tsxPath),
      `const element = <div />;
const config = useApi.mock.calls[0][0];`,
    );

    expect(runCheck(rootDir)).toHaveLength(1);
    fs.writeFileSync(path.join(rootDir, INVENTORY_PATH), JSON.stringify({ version: 1, files: [checkedPath] }));
    expect(runCheck(rootDir)).toHaveLength(1);
  });

  it("keeps the production inventory and its clean result independently fixed", () => {
    const inventory = JSON.parse(fs.readFileSync(INVENTORY_PATH, "utf8")) as { version: number; files: string[] };
    const issues = runCheck();

    expect(inventory.version).toBe(1);
    expect(inventory.files).toEqual([...EXPECTED_PRODUCTION_FILES]);
    expect(
      new Map(issues.map((issue) => [issue.file, issues.filter((other) => other.file === issue.file).length])),
    ).toEqual(EXPECTED_PRODUCTION_VIOLATIONS);
    expect(issues).toHaveLength(0);
  });

  it("keeps regular expressions and comment scanning out of the checker implementation", () => {
    const packageSource = fs.readFileSync("scripts/packages/test_quality/call_index_coupling.ts", "utf8");

    expect(hasForbiddenSyntax(packageSource)).toBe(false);
    expect(packageSource.includes("createScanner")).toBe(false);
    expect(packageSource.includes("SingleLineCommentTrivia")).toBe(false);
  });
});
