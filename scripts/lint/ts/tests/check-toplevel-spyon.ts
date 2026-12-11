import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";

const IGNORE_COMMENT = "lint-ignore: top-level-spyon";

const issues: Issue[] = [];
let currentRootDir = process.cwd();

const isSpyOnCall = (node: ts.CallExpression): boolean => {
  const expr = node.expression;
  // vi.spyOn(...)
  if (
    ts.isPropertyAccessExpression(expr) &&
    ts.isIdentifier(expr.expression) &&
    expr.expression.text === "vi" &&
    expr.name.text === "spyOn"
  ) {
    return true;
  }
  // spyOn(...) — bare call
  if (ts.isIdentifier(expr) && expr.text === "spyOn") {
    return true;
  }
  return false;
};

const hasIgnoreComment = (sourceFile: ts.SourceFile, pos: number): boolean => {
  const { line } = sourceFile.getLineAndCharacterOfPosition(pos);
  const lineStart = sourceFile.getPositionOfLineAndCharacter(line, 0);
  const prevLineStart = line > 0 ? sourceFile.getPositionOfLineAndCharacter(line - 1, 0) : -1;

  const fullText = sourceFile.getFullText();
  const checkRange = fullText.slice(Math.max(prevLineStart, 0), lineStart + 200);
  return checkRange.includes(IGNORE_COMMENT);
};

const reportIssue = (sourceFile: ts.SourceFile, pos: number, filePath: string) => {
  const { line, character } = sourceFile.getLineAndCharacterOfPosition(pos);
  issues.push({
    file: path.relative(currentRootDir, filePath),
    line: line + 1,
    column: character + 1,
    message:
      "Top-level vi.spyOn() detected. Move it inside beforeEach() to avoid stale spies after restoreMocks:true resets it between tests.",
  });
};

/**
 * Walk a call expression chain and return true if any call in the chain is vi.spyOn / spyOn.
 * Handles patterns like:
 *   vi.spyOn(...)
 *   vi.spyOn(...).mockImplementation(...)
 *   vi.spyOn(...).mockReturnValue(...).mockImplementation(...)
 */
const chainContainsSpyOn = (expr: ts.Expression): boolean => {
  let node: ts.Expression = expr;
  while (ts.isCallExpression(node)) {
    if (isSpyOnCall(node)) return true;
    // Descend into the callee: for `a.b(...)` the callee is `a.b` (PropertyAccessExpression)
    const callee = node.expression;
    if (ts.isPropertyAccessExpression(callee)) {
      node = callee.expression;
    } else {
      break;
    }
  }
  return false;
};

const checkTopLevelNode = (node: ts.Node, sourceFile: ts.SourceFile, filePath: string): void => {
  if (ts.isExpressionStatement(node)) {
    if (chainContainsSpyOn(node.expression) && !hasIgnoreComment(sourceFile, node.getStart())) {
      reportIssue(sourceFile, node.getStart(), filePath);
    }
    return;
  }
  if (ts.isVariableStatement(node)) {
    for (const decl of node.declarationList.declarations) {
      if (decl.initializer && chainContainsSpyOn(decl.initializer)) {
        if (!hasIgnoreComment(sourceFile, node.getStart())) {
          reportIssue(sourceFile, node.getStart(), filePath);
        }
        break;
      }
    }
  }
};

const checkFile = (filePath: string): void => {
  const content = fs.readFileSync(filePath, "utf8");
  const sourceFile = ts.createSourceFile(filePath, content, ts.ScriptTarget.Latest, true);
  ts.forEachChild(sourceFile, (node) => checkTopLevelNode(node, sourceFile, filePath));
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] => {
  issues.splice(0, issues.length);
  currentRootDir = rootDir;
  const targetDir = path.join(rootDir, "frontend", "src");

  const files = collectRepositoryFiles([targetDir], { extensions: [".test.ts", ".test.tsx"] });
  for (const file of files) {
    checkFile(file);
  }

  return issues;
};

if (isCli(import.meta.url)) {
  void runCli(runCheck, "No top-level vi.spyOn() detected in test files.");
}
