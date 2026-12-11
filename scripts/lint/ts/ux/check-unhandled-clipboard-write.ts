import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";

const IGNORE_COMMENT = "lint-ignore: unhandled-clipboard-write";

let currentRootDir = process.cwd();

const isTestFile = (name: string): boolean => name.includes(".test.");

const hasIgnoreComment = (sourceFile: ts.SourceFile, pos: number): boolean => {
  const { line } = sourceFile.getLineAndCharacterOfPosition(pos);
  const lineStart = sourceFile.getPositionOfLineAndCharacter(line, 0);
  const prevLineStart = line > 0 ? sourceFile.getPositionOfLineAndCharacter(line - 1, 0) : 0;
  const fullText = sourceFile.getFullText();
  const checkRange = fullText.slice(prevLineStart, lineStart + 200);
  return checkRange.includes(IGNORE_COMMENT);
};

/** Return true if `node` is a call to the `copyToClipboard` identifier. */
const isCopyToClipboardCall = (node: ts.Node): node is ts.CallExpression =>
  ts.isCallExpression(node) && ts.isIdentifier(node.expression) && node.expression.text === "copyToClipboard";

/** Return true if `node` (a CallExpression) is immediately followed by a `.catch(...)` in its chain. */
const isChainedWithCatch = (node: ts.CallExpression): boolean => {
  let current: ts.Node = node;
  while (ts.isPropertyAccessExpression(current.parent) && current.parent.expression === current) {
    if (current.parent.name.text === "catch") return true;
    const grandParent = current.parent.parent;
    if (ts.isCallExpression(grandParent) && grandParent.expression === current.parent) {
      current = grandParent;
      continue;
    }
    break;
  }
  return false;
};

/** Function-like node types that establish a boundary for try/catch lookup. */
const isFunctionBoundary = (node: ts.Node): boolean =>
  ts.isArrowFunction(node) ||
  ts.isFunctionExpression(node) ||
  ts.isFunctionDeclaration(node) ||
  ts.isMethodDeclaration(node);

/**
 * Walk up from `node` to the nearest enclosing function body without crossing
 * a further function boundary, and check whether a try/catch wraps it.
 */
const isWrappedInTryCatch = (node: ts.Node): boolean => {
  let current: ts.Node = node;
  while (current.parent) {
    const parent = current.parent;
    if (ts.isTryStatement(parent) && parent.tryBlock === current) {
      return true;
    }
    if (isFunctionBoundary(parent)) {
      return false;
    }
    current = parent;
  }
  return false;
};

const checkFile = (filePath: string, issues: Issue[]): void => {
  const content = fs.readFileSync(filePath, "utf8");
  const sourceFile = ts.createSourceFile(filePath, content, ts.ScriptTarget.Latest, true);

  const visit = (node: ts.Node): void => {
    if (isCopyToClipboardCall(node) && !hasIgnoreComment(sourceFile, node.getStart())) {
      const isAwaited = ts.isAwaitExpression(node.parent);
      const isHandled = isAwaited ? isWrappedInTryCatch(node.parent) : isChainedWithCatch(node);

      if (!isHandled) {
        const { line, character } = sourceFile.getLineAndCharacterOfPosition(node.getStart());
        issues.push({
          file: path.relative(currentRootDir, filePath),
          line: line + 1,
          column: character + 1,
          message:
            "copyToClipboard(...) call has no error handling. Wrap it in try/catch (or add .catch(...)) so clipboard write failures surface to the user.",
        });
      }
    }
    ts.forEachChild(node, visit);
  };

  visit(sourceFile);
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] => {
  currentRootDir = rootDir;
  const targetDir = path.join(rootDir, "frontend", "src");
  const issues: Issue[] = [];

  for (const file of collectRepositoryFiles([targetDir], {
    extensions: [".ts", ".tsx"],
    includeFile: (filePath) => !isTestFile(path.basename(filePath)),
  })) {
    checkFile(file, issues);
  }

  return issues;
};

if (isCli(import.meta.url)) {
  void runCli(runCheck, "No unhandled copyToClipboard() calls detected.");
}
