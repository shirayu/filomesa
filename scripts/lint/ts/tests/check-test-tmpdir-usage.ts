import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";

const isProcessCwdCall = (node: ts.Node): boolean =>
  ts.isCallExpression(node) &&
  ts.isPropertyAccessExpression(node.expression) &&
  ts.isIdentifier(node.expression.expression) &&
  node.expression.expression.text === "process" &&
  node.expression.name.text === "cwd";

const hasProcessCwdArg = (node: ts.CallExpression): boolean => node.arguments.some((arg) => isProcessCwdCall(arg));

const checkFile = (filePath: string, rootDir: string): Issue[] => {
  const content = fs.readFileSync(filePath, "utf8");
  const sourceFile = ts.createSourceFile(filePath, content, ts.ScriptTarget.Latest, true);
  const issues: Issue[] = [];

  const visit = (node: ts.Node) => {
    if (
      ts.isCallExpression(node) &&
      ts.isPropertyAccessExpression(node.expression) &&
      ts.isIdentifier(node.expression.expression) &&
      node.expression.expression.text === "path" &&
      node.expression.name.text === "join" &&
      hasProcessCwdArg(node)
    ) {
      const { line, character } = sourceFile.getLineAndCharacterOfPosition(node.getStart());
      issues.push({
        file: path.relative(rootDir, filePath),
        line: line + 1,
        column: character + 1,
        message:
          'path.join(process.cwd(), ...) used as temp dir — use fs.mkdtempSync(path.join(os.tmpdir(), "prefix-")) instead to avoid collisions and leaking into the repo root',
      });
    }
    ts.forEachChild(node, visit);
  };

  ts.forEachChild(sourceFile, visit);
  return issues;
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] => {
  const scriptsDir = path.join(rootDir, "scripts");
  if (!fs.existsSync(scriptsDir)) return [];
  return collectRepositoryFiles([scriptsDir], { extensions: [".test.ts"] }).flatMap((f) => checkFile(f, rootDir));
};

if (isCli(import.meta.url)) {
  void runCli(runCheck, "All test files use os.tmpdir() for temporary directories.");
}
