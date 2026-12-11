import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../lib/lint-runner";
import { collectRepositoryFiles } from "../../lib/repository-files";

const TYPESCRIPT_EXTENSIONS = [".cts", ".mts", ".ts", ".tsx"] as const;

const issueAt = (rootDir: string, filePath: string, source: ts.SourceFile, node: ts.Node): Issue => {
  const position = source.getLineAndCharacterOfPosition(node.getStart(source));
  return {
    file: path.relative(rootDir, filePath).replaceAll(path.sep, "/"),
    line: position.line + 1,
    column: position.character + 1,
    message: "TypeScript `as never` assertions are forbidden; narrow the value or validate it at the boundary.",
  };
};

const checkSourceFile = (rootDir: string, filePath: string): Issue[] => {
  const source = ts.createSourceFile(filePath, fs.readFileSync(filePath, "utf8"), ts.ScriptTarget.Latest, true);
  const issues: Issue[] = [];
  const visit = (node: ts.Node): void => {
    if (
      (ts.isAsExpression(node) || ts.isTypeAssertionExpression(node)) &&
      node.type.kind === ts.SyntaxKind.NeverKeyword
    ) {
      issues.push(issueAt(rootDir, filePath, source, node));
    }
    ts.forEachChild(node, visit);
  };
  visit(source);
  return issues;
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] =>
  collectRepositoryFiles([path.join(rootDir, "frontend", "src"), path.join(rootDir, "scripts")], {
    extensions: TYPESCRIPT_EXTENSIONS,
  }).flatMap((filePath) => checkSourceFile(rootDir, filePath));
