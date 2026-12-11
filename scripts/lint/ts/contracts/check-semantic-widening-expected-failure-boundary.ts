import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";

// regex: justified - parses repository source for repository analysis or contract tooling
const TARGET_FILE_PATTERN = /^widening.*\.test\.ts$/;
const ALLOWED_CALLS = new Set(["actualWideningSummary", "expectWideningSummary"]);

const callName = (node: ts.CallExpression): string | undefined => {
  const expression = node.expression;
  if (ts.isIdentifier(expression)) return expression.text;
  if (ts.isPropertyAccessExpression(expression)) return expression.name.text;
  return undefined;
};

const isItFailsCall = (node: ts.CallExpression): boolean => {
  const expression = node.expression;
  return (
    ts.isPropertyAccessExpression(expression) &&
    expression.name.text === "fails" &&
    ts.isIdentifier(expression.expression) &&
    expression.expression.text === "it"
  );
};

// Assumes `it.fails("title", callback)`; a title-less `it.fails(callback)` form
// would put the callback at arguments[0] and go undetected. All current
// widening matrix files use the titled form, so this is untested but unused.
const callbackBody = (node: ts.CallExpression): ts.ConciseBody | undefined => {
  const callback = node.arguments[1];
  if (!callback || (!ts.isArrowFunction(callback) && !ts.isFunctionExpression(callback))) return undefined;
  return callback.body;
};

const reportIssue = (rootDir: string, filePath: string, sourceFile: ts.SourceFile, node: ts.Node): Issue => {
  const { line, character } = sourceFile.getLineAndCharacterOfPosition(node.getStart(sourceFile));
  return {
    file: path.relative(rootDir, filePath),
    line: line + 1,
    column: character + 1,
    message:
      "semantic widening it.fails callbacks may only call actualWideningSummary() and expectWideningSummary(); run selectors, fixture builders, AST guards, checker-state guards, and direct expect() assertions outside expected-failure callbacks.",
  };
};

const collectUnexpectedCalls = (node: ts.Node): ts.CallExpression[] => {
  const calls: ts.CallExpression[] = [];
  const visit = (innerNode: ts.Node): void => {
    if (ts.isCallExpression(innerNode)) {
      const name = callName(innerNode);
      if (!name || !ALLOWED_CALLS.has(name)) calls.push(innerNode);
    }
    ts.forEachChild(innerNode, visit);
  };
  visit(node);
  return calls;
};

const checkFile = (rootDir: string, filePath: string): Issue[] => {
  const sourceText = fs.readFileSync(filePath, "utf8");
  const sourceFile = ts.createSourceFile(filePath, sourceText, ts.ScriptTarget.Latest, true, ts.ScriptKind.TS);
  const issues: Issue[] = [];

  const visit = (node: ts.Node): void => {
    if (ts.isCallExpression(node) && isItFailsCall(node)) {
      const body = callbackBody(node);
      if (body) {
        for (const call of collectUnexpectedCalls(body)) {
          issues.push(reportIssue(rootDir, filePath, sourceFile, call));
        }
      }
    }
    ts.forEachChild(node, visit);
  };
  visit(sourceFile);
  return issues;
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] =>
  collectRepositoryFiles([path.join(rootDir, "scripts", "lint", "ts", "contracts")], {
    extensions: [".ts"],
    includeFile: (filePath) => TARGET_FILE_PATTERN.test(path.basename(filePath)),
  }).flatMap((filePath) => checkFile(rootDir, filePath));

if (isCli(import.meta.url)) {
  void runCli(runCheck, "Semantic widening expected-failure boundaries are clean.");
}
