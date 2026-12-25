import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";
import { has_typescript_exemption } from "../../../packages/test_quality/exemption";

const ALLOWED_FILES = new Set(["frontend/src/hooks/useNavigationLeaveGuard.ts"]);
const EXEMPTION_RULE = "navigation-leave-guard-exempt";

let currentRootDir = process.cwd();

const isTestFile = (name: string): boolean => name.includes(".test.") || name.includes(".spec.");

const relativePath = (filePath: string): string => path.relative(currentRootDir, filePath).replaceAll(path.sep, "/");

const hasExemption = (sourceFile: ts.SourceFile, node: ts.Node): boolean => {
  const { line } = sourceFile.getLineAndCharacterOfPosition(node.getStart());
  const lineStart = sourceFile.getPositionOfLineAndCharacter(line, 0);
  const previousLineStart = line > 0 ? sourceFile.getPositionOfLineAndCharacter(line - 1, 0) : 0;
  return has_typescript_exemption(sourceFile.text, previousLineStart, lineStart + 200, EXEMPTION_RULE);
};

const issueAt = (filePath: string, sourceFile: ts.SourceFile, node: ts.Node, message: string): Issue => {
  const { line, character } = sourceFile.getLineAndCharacterOfPosition(node.getStart());
  return {
    file: relativePath(filePath),
    line: line + 1,
    column: character + 1,
    message,
  };
};

const stringArg = (call: ts.CallExpression, index: number): string | null => {
  const argument = call.arguments[index];
  return argument && ts.isStringLiteral(argument) ? argument.text : null;
};

const receiverText = (expression: ts.PropertyAccessExpression): string => expression.expression.getText();

const isForbiddenEventListener = (call: ts.CallExpression): boolean => {
  if (!ts.isPropertyAccessExpression(call.expression) || call.expression.name.text !== "addEventListener") {
    return false;
  }
  const eventName = stringArg(call, 0);
  if (eventName === "beforeunload" || eventName === "popstate") {
    return true;
  }
  return eventName === "click" && receiverText(call.expression) === "document";
};

const isForbiddenHistoryCall = (call: ts.CallExpression): boolean => {
  if (!ts.isPropertyAccessExpression(call.expression)) return false;
  if (call.expression.name.text !== "pushState" && call.expression.name.text !== "back") return false;
  const receiver = receiverText(call.expression);
  return receiver === "window.history" || receiver === "history";
};

const checkFile = (filePath: string, issues: Issue[]): void => {
  const relPath = relativePath(filePath);
  if (ALLOWED_FILES.has(relPath)) return;

  const sourceFile = ts.createSourceFile(filePath, fs.readFileSync(filePath, "utf8"), ts.ScriptTarget.Latest, true);

  const visit = (node: ts.Node): void => {
    if (ts.isCallExpression(node)) {
      let message: string | undefined;
      if (isForbiddenEventListener(node)) {
        message =
          "Route-leave/browser-leave navigation listeners must go through useNavigationLeaveGuard. Add a reasoned navigation-leave-guard exemption only for non-confirmation unload cleanup.";
      } else if (isForbiddenHistoryCall(node)) {
        message = "History sentinel operations for leave confirmation must go through useNavigationLeaveGuard.";
      }

      if (message !== undefined && !hasExemption(sourceFile, node)) {
        issues.push(issueAt(filePath, sourceFile, node, message));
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
  void runCli(() => runCheck(), "Navigation leave guard usage passed.");
}
