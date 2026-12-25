import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";
import { has_typescript_exemption } from "../../../packages/test_quality/exemption";

const ALLOWED_FILES = new Set(["frontend/src/hooks/useSafeSearchParams.ts"]);
const EXEMPTION_RULE = "safe-search-params-exempt";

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

const isReactRouterModule = (moduleSpecifier: ts.Expression): boolean =>
  ts.isStringLiteral(moduleSpecifier) && moduleSpecifier.text === "react-router";

const checkFile = (filePath: string, issues: Issue[]): void => {
  const relPath = relativePath(filePath);
  if (ALLOWED_FILES.has(relPath)) return;

  const sourceFile = ts.createSourceFile(filePath, fs.readFileSync(filePath, "utf8"), ts.ScriptTarget.Latest, true);

  const visit = (node: ts.Node): void => {
    if (
      ts.isImportDeclaration(node) &&
      isReactRouterModule(node.moduleSpecifier) &&
      node.importClause?.namedBindings &&
      ts.isNamedImports(node.importClause.namedBindings)
    ) {
      for (const element of node.importClause.namedBindings.elements) {
        const importedName = (element.propertyName ?? element.name).text;
        if (importedName === "useSearchParams" && !hasExemption(sourceFile, node)) {
          issues.push(
            issueAt(
              filePath,
              sourceFile,
              element,
              "Route-scoped URL query state must go through useSafeSearchParams instead of react-router's useSearchParams directly, so a stale async resolution cannot fire setSearchParams after this component has navigated away.",
            ),
          );
        }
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
  void runCli(() => runCheck(), "Safe search params usage passed.");
}
