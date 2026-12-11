import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";

const LINT_RUNNER_MODULE = "scripts/lib/lint-runner";
const IGNORED_FILES = new Set(["check-lint-runner-usage.ts", "lib/lint-runner.ts"]);

const importsLintRunner = (sourceFile: ts.SourceFile): boolean => {
  for (const stmt of sourceFile.statements) {
    if (!ts.isImportDeclaration(stmt)) continue;
    const mod = (stmt.moduleSpecifier as ts.StringLiteral).text;
    if (mod === "./lib/lint-runner" || mod.endsWith("/lib/lint-runner")) return true;
  }
  return false;
};

const exportsRunCheck = (sourceFile: ts.SourceFile): boolean => {
  for (const stmt of sourceFile.statements) {
    if (ts.isVariableStatement(stmt) && stmt.modifiers?.some((m) => m.kind === ts.SyntaxKind.ExportKeyword)) {
      for (const decl of stmt.declarationList.declarations) {
        if (ts.isIdentifier(decl.name) && decl.name.text === "runCheck") return true;
      }
    }
  }
  return false;
};

const findConsoleCallsInRunCheck = (sourceFile: ts.SourceFile, filePath: string, rootDir: string): Issue[] => {
  const issues: Issue[] = [];

  const visitInsideRunCheck = (node: ts.Node) => {
    if (
      ts.isCallExpression(node) &&
      ts.isPropertyAccessExpression(node.expression) &&
      ts.isIdentifier(node.expression.expression) &&
      node.expression.expression.text === "console"
    ) {
      const { line, character } = sourceFile.getLineAndCharacterOfPosition(node.getStart());
      issues.push({
        file: path.relative(rootDir, filePath),
        line: line + 1,
        column: character + 1,
        message: `console.${node.expression.name.text}() inside runCheck() — move output to runCli() in scripts/lib/lint-runner.ts`,
      });
    }
    ts.forEachChild(node, visitInsideRunCheck);
  };

  for (const stmt of sourceFile.statements) {
    if (!ts.isVariableStatement(stmt) || !stmt.modifiers?.some((m) => m.kind === ts.SyntaxKind.ExportKeyword)) continue;
    for (const decl of stmt.declarationList.declarations) {
      if (!ts.isIdentifier(decl.name) || decl.name.text !== "runCheck") continue;
      if (decl.initializer) {
        ts.forEachChild(decl.initializer, visitInsideRunCheck);
      }
    }
  }

  return issues;
};

const checkFile = (filePath: string, rootDir: string): Issue[] => {
  const scriptsDir = rootDir.endsWith("scripts") ? rootDir : path.join(rootDir, "scripts");
  const relativeToScripts = path.relative(scriptsDir, filePath).replaceAll(path.sep, "/");
  if (IGNORED_FILES.has(relativeToScripts)) return [];

  const content = fs.readFileSync(filePath, "utf8");
  const sourceFile = ts.createSourceFile(filePath, content, ts.ScriptTarget.Latest, true);

  if (!exportsRunCheck(sourceFile)) return [];

  const issues: Issue[] = [];
  const relative2 = path.relative(rootDir, filePath);

  if (!importsLintRunner(sourceFile)) {
    issues.push({
      file: relative2,
      message: `exports runCheck() but does not import from "${LINT_RUNNER_MODULE}"; use runCli()/isCli() for CLI output`,
    });
  }

  issues.push(...findConsoleCallsInRunCheck(sourceFile, filePath, rootDir));
  return issues;
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] => {
  const scriptsDir = rootDir.endsWith("scripts") ? rootDir : path.join(rootDir, "scripts");
  const files = collectRepositoryFiles([scriptsDir], {
    extensions: [".ts"],
    includeFile: (filePath) => !filePath.endsWith(".test.ts"),
  });
  return files.flatMap((f) => checkFile(f, rootDir));
};

if (isCli(import.meta.url)) {
  void runCli(runCheck, "All lint scripts use lint-runner correctly.");
}
