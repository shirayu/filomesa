/** Fixed-inventory AST check for non-contractual mock call-index coupling. */

import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../lib/lint-runner";

export const INVENTORY_PATH = "config/lint/call-index-coupling.json";
const INVENTORY_ROOT = "frontend/src";

type Inventory = {
  version: 1;
  files: string[];
};

const inventoryIssue = (message: string): Issue => ({
  file: INVENTORY_PATH,
  line: 1,
  column: 1,
  message,
});

const isInventoryFilePath = (rootDir: string, value: unknown): value is string => {
  if (typeof value !== "string" || value.includes("\\") || path.posix.isAbsolute(value)) return false;
  if (!value.startsWith(`${INVENTORY_ROOT}/`) || value !== path.posix.normalize(value)) return false;
  if (!value.endsWith(".test.ts") && !value.endsWith(".test.tsx")) return false;

  const inventoryRoot = path.resolve(rootDir, INVENTORY_ROOT);
  const candidate = path.resolve(rootDir, value);
  const relative = path.relative(inventoryRoot, candidate);
  return relative !== "" && relative !== ".." && !relative.startsWith(`..${path.sep}`) && !path.isAbsolute(relative);
};

const loadInventory = (rootDir: string): Inventory | Issue[] => {
  const absolutePath = path.join(rootDir, INVENTORY_PATH);
  if (!fs.existsSync(absolutePath)) return [inventoryIssue("call-index coupling inventory is missing")];

  let payload: unknown;
  try {
    payload = JSON.parse(fs.readFileSync(absolutePath, "utf8"));
  } catch {
    return [inventoryIssue("call-index coupling inventory must be valid JSON")];
  }
  if (typeof payload !== "object" || payload === null)
    return [inventoryIssue("call-index coupling inventory is invalid")];

  const candidate = payload as Partial<Inventory>;
  if (candidate.version !== 1 || !Array.isArray(candidate.files) || candidate.files.length === 0) {
    return [inventoryIssue("call-index coupling inventory must contain version 1 and test file paths")];
  }
  if (!candidate.files.every((file) => isInventoryFilePath(rootDir, file))) {
    return [inventoryIssue("call-index coupling inventory contains an invalid test file path")];
  }
  if (new Set(candidate.files).size !== candidate.files.length) {
    return [inventoryIssue("call-index coupling inventory contains duplicate test file paths")];
  }

  const missing = candidate.files.filter((file) => !fs.existsSync(path.join(rootDir, file)));
  if (missing.length > 0) {
    return missing.map((file) => ({
      ...inventoryIssue(`call-index coupling inventory file is missing: ${file}`),
      file,
    }));
  }
  return { version: 1, files: candidate.files };
};

const scriptKindFor = (relativePath: string): ts.ScriptKind =>
  relativePath.endsWith(".tsx") ? ts.ScriptKind.TSX : ts.ScriptKind.TS;

const isMockCallsIndex = (node: ts.ElementAccessExpression): boolean =>
  ts.isPropertyAccessExpression(node.expression) &&
  node.expression.name.text === "calls" &&
  ts.isPropertyAccessExpression(node.expression.expression) &&
  node.expression.expression.name.text === "mock";

const isNthCallAssertion = (node: ts.CallExpression): boolean =>
  ts.isPropertyAccessExpression(node.expression) && node.expression.name.text === "toHaveBeenNthCalledWith";

const issueAt = (sourceFile: ts.SourceFile, file: string, position: number): Issue => {
  const { line, character } = sourceFile.getLineAndCharacterOfPosition(position);
  return {
    file,
    line: line + 1,
    column: character + 1,
    message:
      "Mock call index couples this test to invocation order or argument position; prefer toHaveBeenCalledWith(expect.objectContaining(...)).",
  };
};

const checkFile = (rootDir: string, relativePath: string): Issue[] => {
  const absolutePath = path.join(rootDir, relativePath);
  const sourceFile = ts.createSourceFile(
    absolutePath,
    fs.readFileSync(absolutePath, "utf8"),
    ts.ScriptTarget.Latest,
    true,
    scriptKindFor(relativePath),
  );
  const issues: Issue[] = [];
  const visit = (node: ts.Node): void => {
    if (
      (ts.isElementAccessExpression(node) && isMockCallsIndex(node)) ||
      (ts.isCallExpression(node) && isNthCallAssertion(node))
    ) {
      issues.push(issueAt(sourceFile, relativePath, node.getStart(sourceFile)));
    }
    ts.forEachChild(node, visit);
  };
  ts.forEachChild(sourceFile, visit);
  return issues;
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] => {
  const inventory = loadInventory(rootDir);
  return Array.isArray(inventory) ? inventory : inventory.files.flatMap((file) => checkFile(rootDir, file));
};
