import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";

const CHECKER_EXCLUDED_DIRECTORIES = ["test"];
// regex: justified - parses repository source for repository analysis or contract tooling
const ERROR_CODE_LITERAL_PATTERN = /^error\.[^\s]+$/;
// regex: justified - parses repository source for repository analysis or contract tooling
const EXACT_CONTRACT_LITERAL_PATTERN = /^(workflow|trigger|step)\.[^\s]+$/;
// regex: justified - parses repository source for repository analysis or contract tooling
const LINE_LEVEL_ALLOW_PATTERN = /lint:\s*contract-literal-ok\s*-\s*\S/;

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

const isContractLiteral = (value: string): boolean => {
  return ERROR_CODE_LITERAL_PATTERN.test(value) || EXACT_CONTRACT_LITERAL_PATTERN.test(value);
};

const hasLineLevelAllowAnnotation = (sourceFile: ts.SourceFile, sourceText: string, pos: number): boolean => {
  const { line } = sourceFile.getLineAndCharacterOfPosition(pos);
  // regex: justified - parses repository source for repository analysis or contract tooling
  const lines = sourceText.split(/\r?\n/);
  const sameLine = lines[line] ?? "";
  const previousLine = line > 0 ? (lines[line - 1] ?? "") : "";
  return LINE_LEVEL_ALLOW_PATTERN.test(sameLine) || LINE_LEVEL_ALLOW_PATTERN.test(previousLine);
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

const checkFile = (filePath: string) => {
  if (shouldSkipFile(filePath)) {
    return;
  }

  const sourceText = fs.readFileSync(filePath, "utf8");
  const sourceFile = ts.createSourceFile(filePath, sourceText, ts.ScriptTarget.Latest, true);

  const matched: Array<{ pos: number; value: string }> = [];

  const isTranslationKeyLiteral = (node: ts.StringLiteral | ts.NoSubstitutionTemplateLiteral): boolean => {
    const parent = node.parent;
    if (!ts.isCallExpression(parent) || parent.arguments[0] !== node) {
      return false;
    }
    if (ts.isIdentifier(parent.expression) && parent.expression.text === "t") {
      return true;
    }
    if (ts.isPropertyAccessExpression(parent.expression) && parent.expression.name.text === "t") {
      return true;
    }
    return false;
  };

  const visit = (node: ts.Node) => {
    if (ts.isStringLiteral(node) || ts.isNoSubstitutionTemplateLiteral(node)) {
      const value = node.text;
      if (
        isContractLiteral(value) &&
        !isTranslationKeyLiteral(node) &&
        !hasLineLevelAllowAnnotation(sourceFile, sourceText, node.getStart(sourceFile))
      ) {
        matched.push({ pos: node.getStart(sourceFile), value });
      }
    }
    ts.forEachChild(node, visit);
  };

  ts.forEachChild(sourceFile, visit);

  if (matched.length === 0) {
    return;
  }

  for (const item of matched) {
    reportIssue(
      sourceFile,
      item.pos,
      `Contract literal "${item.value}" requires generated contract constants or a same-line/preceding-line "lint: contract-literal-ok - <reason>" annotation.`,
      filePath,
    );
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
    checkFile(file);
  }

  return issues;
};

if (isCli(import.meta.url)) {
  void runCli(runCheck, "No contract literal violations detected.");
}
