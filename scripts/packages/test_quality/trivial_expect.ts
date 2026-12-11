/** Detect Vitest/Jest assertions whose input and expected value are both `true`. */

import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../lib/lint-runner";
import { collectRepositoryFiles } from "../../lib/repository-files";
import { line_allows_rule, parse_typescript_exemption } from "./exemption";

const RULE = "allow-trivial-assert";
const TYPESCRIPT_TEST_ROOTS = ["frontend", "scripts"] as const;

export const runCheck = (
  rootDir: string = process.cwd(),
  testRoots: readonly string[] = TYPESCRIPT_TEST_ROOTS,
): Issue[] =>
  testRoots.flatMap((testRoot) => {
    const absoluteTestRoot = path.join(rootDir, testRoot);
    return fs.existsSync(absoluteTestRoot)
      ? testFiles(absoluteTestRoot).flatMap((filePath) => scanFile(rootDir, filePath))
      : [];
  });

const testFiles = (directory: string): string[] =>
  collectRepositoryFiles([directory], {
    extensions: [
      ".test.ts",
      ".test.tsx",
      ".test.js",
      ".test.jsx",
      ".test.cts",
      ".test.mts",
      ".test.cjs",
      ".test.mjs",
      ".spec.ts",
      ".spec.tsx",
      ".spec.js",
      ".spec.jsx",
      ".spec.cts",
      ".spec.mts",
      ".spec.cjs",
      ".spec.mjs",
    ],
  });

const scanFile = (rootDir: string, filePath: string): Issue[] => {
  const source = fs.readFileSync(filePath, "utf8");
  const sourceFile = ts.createSourceFile(filePath, source, ts.ScriptTarget.Latest, true);
  const lines = source.split("\n");
  const issues: Issue[] = [];
  const visit = (node: ts.Node): void => {
    if (ts.isCallExpression(node) && isTrivialExpect(node)) {
      const position = sourceFile.getLineAndCharacterOfPosition(node.getStart(sourceFile));
      const sourceLine = lines[position.line] ?? "";
      if (!line_allows_rule(parse_typescript_exemption(sourceLine), RULE)) {
        issues.push({
          file: path.relative(rootDir, filePath),
          line: position.line + 1,
          column: position.character + 1,
          message: "test expectation is always true",
        });
      }
    }
    ts.forEachChild(node, visit);
  };
  visit(sourceFile);
  return issues;
};

const isTrivialExpect = (node: ts.CallExpression): boolean => {
  if (!ts.isPropertyAccessExpression(node.expression) || !isTrueExpect(node.expression.expression)) {
    return false;
  }
  const matcher = node.expression.name.text;
  return (
    (matcher === "toBe" && node.arguments.length === 1 && node.arguments[0]?.kind === ts.SyntaxKind.TrueKeyword) ||
    (matcher === "toBeTruthy" && node.arguments.length === 0)
  );
};

const isTrueExpect = (node: ts.Expression): boolean =>
  ts.isCallExpression(node) &&
  ts.isIdentifier(node.expression) &&
  node.expression.text === "expect" &&
  node.arguments.length === 1 &&
  node.arguments[0]?.kind === ts.SyntaxKind.TrueKeyword;
