import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";

// regex: justified - parses repository source for repository analysis or contract tooling
const VERSION_LITERAL_PATTERN = /^\d+\.\d+$/;
const FORMAT_VERSION_KEYS = new Set(["format_version"]);
const FORBIDDEN_DUPLICATE_CONST = "WORKFLOW_DEBUG_SCHEMA_VERSION";

const CHECKER_EXCLUDED_DIRECTORIES = ["test"];

const issues: Issue[] = [];
let currentRootDir = process.cwd();

const shouldSkipFile = (filePath: string): boolean => {
  // regex: justified - parses repository source for repository analysis or contract tooling
  const normalized = filePath.replace(/\\/g, "/");
  return (
    normalized.endsWith(".gen.ts") ||
    normalized.endsWith(".test.ts") ||
    normalized.endsWith(".test.tsx") ||
    normalized.includes(".test-helpers.") ||
    normalized.includes("/__tests__/")
  );
};

const hasContractSourceAnnotation = (sourceText: string): boolean => {
  return sourceText.includes("contract-source:");
};

const reportIssue = (sourceFile: ts.SourceFile, pos: number, message: string, filePath: string) => {
  const { line, character } = sourceFile.getLineAndCharacterOfPosition(pos);
  issues.push({
    file: path.relative(currentRootDir, filePath),
    line: line + 1,
    column: character + 1,
    message,
  });
};

const getPropertyKeyText = (node: ts.PropertyAssignment): string | null => {
  if (ts.isIdentifier(node.name) || ts.isStringLiteral(node.name)) {
    return node.name.text;
  }
  return null;
};

const checkPropertyAssignment = (node: ts.PropertyAssignment, sourceFile: ts.SourceFile, filePath: string) => {
  const keyText = getPropertyKeyText(node);
  if (!keyText || !FORMAT_VERSION_KEYS.has(keyText)) {
    return;
  }
  if (!ts.isStringLiteral(node.initializer) || !VERSION_LITERAL_PATTERN.test(node.initializer.text)) {
    return;
  }
  reportIssue(
    sourceFile,
    node.initializer.getStart(sourceFile),
    `Version literal "${node.initializer.text}" for key "${keyText}" must use a typed constant (e.g. ExportFormatVersion from generated types) instead of a raw string literal.`,
    filePath,
  );
};

const checkVersionLiterals = (filePath: string) => {
  if (shouldSkipFile(filePath)) {
    return;
  }

  const sourceText = fs.readFileSync(filePath, "utf8");
  if (hasContractSourceAnnotation(sourceText)) {
    return;
  }

  const sourceFile = ts.createSourceFile(filePath, sourceText, ts.ScriptTarget.Latest, true);

  const visit = (node: ts.Node) => {
    if (ts.isPropertyAssignment(node)) {
      checkPropertyAssignment(node, sourceFile, filePath);
    }
    ts.forEachChild(node, visit);
  };

  ts.forEachChild(sourceFile, visit);
};

const checkForbiddenDuplicateConst = (files: string[]) => {
  const matchingFiles: string[] = [];

  for (const filePath of files) {
    if (shouldSkipFile(filePath)) {
      continue;
    }
    const sourceText = fs.readFileSync(filePath, "utf8");
    // regex: justified - parses repository source for repository analysis or contract tooling
    if (new RegExp(`const\\s+${FORBIDDEN_DUPLICATE_CONST}\\s*=`).test(sourceText)) {
      matchingFiles.push(filePath);
    }
  }

  if (matchingFiles.length > 0) {
    for (const filePath of matchingFiles) {
      issues.push({
        file: path.relative(currentRootDir, filePath),
        message: `"${FORBIDDEN_DUPLICATE_CONST}" must not be defined locally. Import WORKFLOW_ACTIVITY_LOG_SCHEMA_VERSION from "@/features/chat/activityLog/types" instead.`,
      });
    }
  }
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] => {
  issues.splice(0, issues.length);
  currentRootDir = rootDir;

  const targetDir = path.join(rootDir, "frontend", "src");
  const files = collectRepositoryFiles([targetDir], {
    additionalExcludedDirectories: CHECKER_EXCLUDED_DIRECTORIES,
    extensions: [".ts", ".tsx"],
  });

  for (const file of files) {
    checkVersionLiterals(file);
  }
  checkForbiddenDuplicateConst(files);

  return issues;
};

if (isCli(import.meta.url)) {
  void runCli(runCheck, "No output version literal violations detected.");
}
