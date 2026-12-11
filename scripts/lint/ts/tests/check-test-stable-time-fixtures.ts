import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import config from "../../../../config/tests/stable-time-fixtures.json" with { type: "json" };
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";
import { has_typescript_directive, has_typescript_exemption } from "../../../packages/test_quality/exemption";

// regex: justified - parses repository source for repository analysis or contract tooling
const TEST_FILE_PATTERN = /\.(?:test|spec|integration\.test)\.tsx?$/;
const EXEMPTION_RULE = "stable-time-exempt";

type StableTimeConfig = {
  fieldNamePatternGroups: Record<string, string[]>;
  allowedFieldNames: string[];
  literalPatternGroups: Record<string, string[]>;
};

const stableTimeConfig = config as StableTimeConfig;
const fieldNamePatterns = Object.values(stableTimeConfig.fieldNamePatternGroups)
  .flat()
  // regex: justified - parses repository source for repository analysis or contract tooling
  .map((pattern) => new RegExp(`^(?:${pattern})$`));
const allowedFieldNames = new Set(stableTimeConfig.allowedFieldNames);
const literalPatterns = Object.values(stableTimeConfig.literalPatternGroups)
  .flat()
  // regex: justified - parses repository source for repository analysis or contract tooling
  .map((pattern) => new RegExp(pattern));

const toRepoRelative = (rootDir: string, filePath: string): string =>
  path.relative(rootDir, filePath).replaceAll(path.sep, "/");

const issueAt = (rootDir: string, filePath: string, source: ts.SourceFile, node: ts.Node, message: string): Issue => {
  const { line, character } = source.getLineAndCharacterOfPosition(node.getStart(source));
  return { file: toRepoRelative(rootDir, filePath), line: line + 1, column: character + 1, message };
};

const hasReasonedExemption = (source: ts.SourceFile, node: ts.Node): boolean => {
  const { line } = source.getLineAndCharacterOfPosition(node.getStart(source));
  const fromLine = Math.max(0, line - 3);
  const from = source.getPositionOfLineAndCharacter(fromLine, 0);
  return has_typescript_exemption(source.text, from, node.getStart(source), EXEMPTION_RULE);
};

const malformedExemptionIssues = (rootDir: string, filePath: string, source: ts.SourceFile): Issue[] => {
  const issues: Issue[] = [];
  if (has_typescript_exemption(source.text, 0, source.text.length, EXEMPTION_RULE)) {
    return issues;
  }
  if (has_typescript_directive(source.text, EXEMPTION_RULE)) {
    const pos = source.text.indexOf(`lint: ${EXEMPTION_RULE}`);
    const { line, character } = source.getLineAndCharacterOfPosition(pos);
    issues.push({
      file: toRepoRelative(rootDir, filePath),
      line: line + 1,
      column: character + 1,
      message: 'Stable time fixture exemption requires "lint: stable-time-exempt - <reason>".',
    });
  }
  return issues;
};

const propertyNameText = (name: ts.PropertyName | ts.JsxAttributeName): string | null => {
  if (ts.isIdentifier(name) || ts.isStringLiteral(name) || ts.isNumericLiteral(name)) return name.text;
  return null;
};

const isTimeSensitiveFieldName = (name: string): boolean =>
  !allowedFieldNames.has(name) && fieldNamePatterns.some((pattern) => pattern.test(name));

const isFixedTimeLiteral = (text: string): boolean => literalPatterns.some((pattern) => pattern.test(text));

const containsFixedTimeLiteral = (node: ts.Node): boolean => {
  let found = false;
  const visit = (child: ts.Node): void => {
    if (found) return;
    if ((ts.isStringLiteral(child) || ts.isNoSubstitutionTemplateLiteral(child)) && isFixedTimeLiteral(child.text)) {
      found = true;
      return;
    }
    ts.forEachChild(child, visit);
  };
  visit(node);
  return found;
};

const hasSetSystemTimeCall = (source: ts.SourceFile): boolean => {
  let found = false;
  const visit = (node: ts.Node): void => {
    if (found) return;
    if (
      ts.isCallExpression(node) &&
      ts.isPropertyAccessExpression(node.expression) &&
      ts.isIdentifier(node.expression.expression) &&
      node.expression.expression.text === "vi" &&
      node.expression.name.text === "setSystemTime"
    ) {
      found = true;
      return;
    }
    ts.forEachChild(node, visit);
  };
  ts.forEachChild(source, visit);
  return found;
};

const checkFile = (rootDir: string, filePath: string): Issue[] => {
  const source = ts.createSourceFile(filePath, fs.readFileSync(filePath, "utf8"), ts.ScriptTarget.Latest, true);
  const issues = malformedExemptionIssues(rootDir, filePath, source);
  if (hasSetSystemTimeCall(source)) return issues;

  const report = (node: ts.Node, fieldName: string): void => {
    if (hasReasonedExemption(source, node)) return;
    issues.push(
      issueAt(
        rootDir,
        filePath,
        source,
        node,
        `Time-sensitive test fixture field "${fieldName}" must not use a fixed date/time literal. Use a Date.now()-relative value, vi.setSystemTime(...), or add "lint: stable-time-exempt - <reason>" for intentional fixed-time coverage.`,
      ),
    );
  };

  const visit = (node: ts.Node): void => {
    if (ts.isPropertyAssignment(node)) {
      const fieldName = propertyNameText(node.name);
      if (fieldName !== null && isTimeSensitiveFieldName(fieldName) && containsFixedTimeLiteral(node.initializer)) {
        report(node, fieldName);
      }
    }
    if (ts.isJsxAttribute(node)) {
      const fieldName = propertyNameText(node.name);
      const initializer = node.initializer;
      if (
        fieldName !== null &&
        initializer &&
        isTimeSensitiveFieldName(fieldName) &&
        containsFixedTimeLiteral(initializer)
      ) {
        report(node, fieldName);
      }
    }
    ts.forEachChild(node, visit);
  };

  ts.forEachChild(source, visit);
  return issues;
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] => {
  const targetDir = path.join(rootDir, "frontend", "src");
  return collectRepositoryFiles([targetDir], {
    includeFile: (filePath) => TEST_FILE_PATTERN.test(path.basename(filePath)),
  }).flatMap((filePath) => checkFile(rootDir, filePath));
};

if (isCli(import.meta.url)) {
  void runCli(runCheck, "Test fixtures avoid fixed literals for time-sensitive fields.");
}
