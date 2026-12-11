import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";

const PERSISTED_ACTION_OUTCOME_FILE = "frontend/src/features/chat/hooks/useChatPersistedActionOutcome.ts";
const STOP_PERSISTED_ACTION_OUTCOME_FILE = "frontend/src/features/chat/hooks/useChatStopPersistedActionOutcome.ts";
const PERSISTED_ACTION_SAVED_FACTORY_NAME = "createPersistedActionSavedResult";
const ALLOWED_FACTORY_FILES = new Set([PERSISTED_ACTION_OUTCOME_FILE, STOP_PERSISTED_ACTION_OUTCOME_FILE]);

const toRepoRelative = (rootDir: string, filePath: string): string =>
  // regex: justified - parses repository source for repository analysis or contract tooling
  path.relative(rootDir, filePath).replace(/\\/g, "/");

const isTestFile = (filePath: string): boolean =>
  // regex: justified - parses repository source for repository analysis or contract tooling
  /(^|[\\/])__tests__([\\/])/.test(filePath) || /\.test\.(ts|tsx)$/.test(filePath);

const reportIssue = (
  issues: Issue[],
  rootDir: string,
  sourceFile: ts.SourceFile,
  filePath: string,
  node: ts.Node,
  message: string,
) => {
  const { line, character } = sourceFile.getLineAndCharacterOfPosition(node.getStart());
  issues.push({
    file: toRepoRelative(rootDir, filePath),
    line: line + 1,
    column: character + 1,
    message,
  });
};

const propertyNameText = (name: ts.PropertyName): string | undefined => {
  if (ts.isIdentifier(name) || ts.isStringLiteral(name) || ts.isNumericLiteral(name)) return name.text;
  return undefined;
};

const objectLiteralHasStringProperty = (node: ts.ObjectLiteralExpression, name: string, value: string): boolean =>
  node.properties.some((property) => {
    if (!ts.isPropertyAssignment(property) || propertyNameText(property.name) !== name) return false;
    return ts.isStringLiteral(property.initializer) && property.initializer.text === value;
  });

const objectLiteralHasProperty = (node: ts.ObjectLiteralExpression, name: string): boolean =>
  node.properties.some((property) => {
    if (!ts.isPropertyAssignment(property) && !ts.isShorthandPropertyAssignment(property)) return false;
    return propertyNameText(property.name) === name;
  });

const reportSavedFactoryCall = (
  issues: Issue[],
  rootDir: string,
  sourceFile: ts.SourceFile,
  filePath: string,
  node: ts.CallExpression,
) => {
  const relativeFile = toRepoRelative(rootDir, filePath);
  if (ALLOWED_FACTORY_FILES.has(relativeFile)) return;
  if (!ts.isIdentifier(node.expression) || node.expression.text !== PERSISTED_ACTION_SAVED_FACTORY_NAME) return;
  reportIssue(
    issues,
    rootDir,
    sourceFile,
    filePath,
    node.expression,
    "Persisted action saved outcomes must be built at the outcome owner so required-step proof coverage is checked.",
  );
};

const reportSavedLiteral = (
  issues: Issue[],
  rootDir: string,
  sourceFile: ts.SourceFile,
  filePath: string,
  node: ts.ObjectLiteralExpression,
) => {
  if (toRepoRelative(rootDir, filePath) === PERSISTED_ACTION_OUTCOME_FILE) return;
  if (!objectLiteralHasStringProperty(node, "status", "saved")) return;
  if (!objectLiteralHasProperty(node, "requiredSteps") && !objectLiteralHasProperty(node, "evidenceByStep")) return;
  reportIssue(
    issues,
    rootDir,
    sourceFile,
    filePath,
    node,
    'Do not construct a persisted action `{ status: "saved" }` literal directly; use the required-step proof owner.',
  );
};

const checkFile = (rootDir: string, filePath: string): Issue[] => {
  if (isTestFile(filePath)) return [];

  const content = fs.readFileSync(filePath, "utf8");
  const sourceFile = ts.createSourceFile(filePath, content, ts.ScriptTarget.Latest, true);
  const issues: Issue[] = [];
  const visit = (node: ts.Node) => {
    if (ts.isCallExpression(node)) {
      reportSavedFactoryCall(issues, rootDir, sourceFile, filePath, node);
    }
    if (ts.isObjectLiteralExpression(node)) {
      reportSavedLiteral(issues, rootDir, sourceFile, filePath, node);
    }
    ts.forEachChild(node, visit);
  };
  ts.forEachChild(sourceFile, visit);
  return issues;
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] => {
  const targetDir = path.join(rootDir, "frontend", "src", "features", "chat");
  return collectRepositoryFiles([targetDir], { extensions: [".ts", ".tsx"] }).flatMap((file) =>
    checkFile(rootDir, file),
  );
};

if (isCli(import.meta.url)) {
  void runCli(runCheck, "No persisted action saved proof bypasses detected.");
}
