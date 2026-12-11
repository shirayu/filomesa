import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";

// regex: justified - parses repository source for repository analysis or contract tooling
const TEST_FILE_PATTERN = /\.(?:test|spec)\.tsx?$/;
// TypeScript 7 moved the compiler API out of `typescript`; both specifiers expose it.
const TYPESCRIPT_IMPORTS: ReadonlySet<string> = new Set(["typescript", "@typescript/typescript6"]);

const issueAt = (rootDir: string, filePath: string, source: ts.SourceFile, node: ts.Node, message: string): Issue => {
  const position = source.getLineAndCharacterOfPosition(node.getStart(source));
  return {
    file: path.relative(rootDir, filePath).replaceAll(path.sep, "/"),
    line: position.line + 1,
    column: position.character + 1,
    message,
  };
};

const checkSourceFile = (rootDir: string, filePath: string): Issue[] => {
  const source = ts.createSourceFile(filePath, fs.readFileSync(filePath, "utf8"), ts.ScriptTarget.Latest, true);
  const issues: Issue[] = [];
  const visit = (node: ts.Node): void => {
    if (
      ts.isImportDeclaration(node) &&
      ts.isStringLiteral(node.moduleSpecifier) &&
      TYPESCRIPT_IMPORTS.has(node.moduleSpecifier.text)
    ) {
      issues.push(
        issueAt(
          rootDir,
          filePath,
          source,
          node,
          "Frontend test sources must not import TypeScript for repository-wide static contract analysis; use the owning custom contract check.",
        ),
      );
    }
    if (
      ts.isCallExpression(node) &&
      ts.isPropertyAccessExpression(node.expression) &&
      ts.isIdentifier(node.expression.expression) &&
      node.expression.expression.text === "ts" &&
      node.expression.name.text === "createProgram"
    ) {
      issues.push(
        issueAt(
          rootDir,
          filePath,
          source,
          node,
          "Frontend test sources must not construct a repository-wide TypeScript Program; use the owning custom contract check.",
        ),
      );
    }
    ts.forEachChild(node, visit);
  };
  visit(source);
  return issues;
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] =>
  collectRepositoryFiles([path.join(rootDir, "frontend", "src")], {
    extensions: [".ts", ".tsx"],
    includeFile: (filePath) => TEST_FILE_PATTERN.test(filePath.replaceAll("\\", "/")),
  }).flatMap((filePath) => checkSourceFile(rootDir, filePath));

if (isCli(import.meta.url))
  void runCli(runCheck, "Frontend test sources do not own repository-wide static contract analysis.");
