import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";

const LEGACY_BOUNDARY_LITERALS = new Set(["__temp__", "__new__", "__empty__"]);
const BOUNDARY_NAMESPACE_PREFIX = "chat-boundary:";
const ALLOWED_RELATIVE_FILES = new Set([
  "frontend/src/features/chat/shared/chatBoundaryKey.ts",
  "frontend/src/features/chat/shared/chatBoundaryKey.node.test.ts",
]);

const toRepoRelative = (rootDir: string, filePath: string): string =>
  // regex: justified - parses repository source for repository analysis or contract tooling
  path.relative(rootDir, filePath).replace(/\\/g, "/");

const isAllowedFile = (rootDir: string, filePath: string): boolean =>
  ALLOWED_RELATIVE_FILES.has(toRepoRelative(rootDir, filePath));

const forbiddenBoundaryLiteral = (value: string): string | undefined => {
  if (LEGACY_BOUNDARY_LITERALS.has(value)) return value;
  if (value.startsWith(BOUNDARY_NAMESPACE_PREFIX)) return value;
  return undefined;
};

const reportIssue = (
  issues: Issue[],
  rootDir: string,
  sourceFile: ts.SourceFile,
  filePath: string,
  node: ts.StringLiteral | ts.NoSubstitutionTemplateLiteral,
  value: string,
) => {
  const { line, character } = sourceFile.getLineAndCharacterOfPosition(node.getStart(sourceFile));
  issues.push({
    file: toRepoRelative(rootDir, filePath),
    line: line + 1,
    column: character + 1,
    message: `Do not hardcode chat boundary literal "${value}"; use CHAT_BOUNDARY_KEYS or chat boundary helpers from features/chat/shared/chatBoundaryKey.`,
  });
};

const checkFile = (rootDir: string, filePath: string): Issue[] => {
  if (isAllowedFile(rootDir, filePath)) return [];

  const sourceText = fs.readFileSync(filePath, "utf8");
  const sourceFile = ts.createSourceFile(filePath, sourceText, ts.ScriptTarget.Latest, true);
  const issues: Issue[] = [];

  const visit = (node: ts.Node): void => {
    if (ts.isStringLiteral(node) || ts.isNoSubstitutionTemplateLiteral(node)) {
      const value = forbiddenBoundaryLiteral(node.text);
      if (value) reportIssue(issues, rootDir, sourceFile, filePath, node, value);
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
  void runCli(runCheck, "No chat boundary literal violations detected.");
}
