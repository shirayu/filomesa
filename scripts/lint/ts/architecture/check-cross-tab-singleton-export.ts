import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";

const TARGET_DIR = path.join("frontend", "src");
const FACTORY_NAME = "createCrossTabEventService";
const ALLOWED_RELATIVE_FILES = new Set(["frontend/src/services/CrossTabEventProvider.tsx"]);

const toRepoRelative = (rootDir: string, filePath: string): string =>
  path.relative(rootDir, filePath).replaceAll(path.sep, "/");

const isTestFile = (filePath: string): boolean =>
  // regex: justified - parses repository source for repository analysis or contract tooling
  /(^|[\\/])__tests__([\\/])/.test(filePath) || /\.test\.(ts|tsx)$/.test(filePath);

const isAllowedFile = (rootDir: string, filePath: string): boolean =>
  ALLOWED_RELATIVE_FILES.has(toRepoRelative(rootDir, filePath));

const isFactoryCall = (node: ts.Node): node is ts.CallExpression =>
  ts.isCallExpression(node) && ts.isIdentifier(node.expression) && node.expression.text === FACTORY_NAME;

const reportIssue = (issues: Issue[], rootDir: string, sourceFile: ts.SourceFile, filePath: string, node: ts.Node) => {
  const { line, character } = sourceFile.getLineAndCharacterOfPosition(node.getStart(sourceFile));
  issues.push({
    file: toRepoRelative(rootDir, filePath),
    line: line + 1,
    column: character + 1,
    message:
      `Do not call ${FACTORY_NAME}() at module scope under any name. ` +
      "This factory owns a fixed-name BroadcastChannel; a module-level instance lets concurrently running " +
      "consumers (including unrelated Vitest worker threads in the same process) share it and receive each " +
      "other's cross-tab envelopes. Consumers must go through @/services/crossTabEventBus, which scopes " +
      "delivery to the instance CrossTabEventProvider registers.",
  });
};

const checkFile = (rootDir: string, filePath: string): Issue[] => {
  if (isTestFile(filePath) || isAllowedFile(rootDir, filePath)) return [];

  const source = ts.createSourceFile(filePath, fs.readFileSync(filePath, "utf8"), ts.ScriptTarget.Latest, true);
  const issues: Issue[] = [];

  const isFunctionBoundary = (node: ts.Node): boolean =>
    ts.isFunctionDeclaration(node) ||
    ts.isFunctionExpression(node) ||
    ts.isArrowFunction(node) ||
    ts.isMethodDeclaration(node) ||
    ts.isClassDeclaration(node) ||
    ts.isClassExpression(node);

  const visitModuleLevelExpression = (node: ts.Node) => {
    if (isFactoryCall(node)) {
      reportIssue(issues, rootDir, source, filePath, node);
      return;
    }
    if (isFunctionBoundary(node)) return;
    ts.forEachChild(node, visitModuleLevelExpression);
  };

  for (const statement of source.statements) {
    visitModuleLevelExpression(statement);
  }

  return issues;
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] => {
  const targetDir = path.join(rootDir, TARGET_DIR);
  return collectRepositoryFiles([targetDir], { extensions: [".ts", ".tsx"] }).flatMap((file) =>
    checkFile(rootDir, file),
  );
};

if (isCli(import.meta.url)) {
  void runCli(runCheck, "No module-level createCrossTabEventService() call detected outside CrossTabEventProvider.");
}
