import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";

// regex: justified - parses repository source for repository analysis or contract tooling
const TEST_FILE_PATTERN = /\.(?:test|spec|stories)\.tsx?$/;
const RULES = ["singleton-effect-owner", "singleton-effect-exempt"] as const;
// regex: justified - parses repository source for repository analysis or contract tooling
const RULE_COMMENT_PATTERN = /lint:\s*(singleton-effect-owner|singleton-effect-exempt)(?:\s*-\s*([^\n*}]+))?/g;
// regex: justified - parses repository source for repository analysis or contract tooling
const OWNER_PATH_PATTERN = /(?:Provider|Manager|Facade|PageEffects|page-effects|facade)/;
// regex: justified - parses repository source for repository analysis or contract tooling
const SUBSCRIPTION_PATTERN = /^subscribe[A-Z]/;
// regex: justified - parses repository source for repository analysis or contract tooling
const SERVICE_SINGLETON_FACTORY_PATTERN = /^create[A-Z].*Service$/;

const toRepoRelative = (rootDir: string, filePath: string): string =>
  path.relative(rootDir, filePath).replaceAll(path.sep, "/");

const shouldSkip = (filePath: string): boolean => {
  const normalized = filePath.replaceAll("\\", "/");
  return normalized.endsWith(".gen.ts") || normalized.includes("/types/api/") || TEST_FILE_PATTERN.test(normalized);
};

const issueAt = (rootDir: string, filePath: string, source: ts.SourceFile, node: ts.Node, message: string): Issue => {
  const { line, character } = source.getLineAndCharacterOfPosition(node.getStart(source));
  return { file: toRepoRelative(rootDir, filePath), line: line + 1, column: character + 1, message };
};

const recentText = (source: ts.SourceFile, node: ts.Node): string => {
  const { line } = source.getLineAndCharacterOfPosition(node.getStart(source));
  const fromLine = Math.max(0, line - 3);
  const from = source.getPositionOfLineAndCharacter(fromLine, 0);
  return source.text.slice(from, node.getStart(source));
};

const hasReasonedComment = (source: ts.SourceFile, node: ts.Node, rule: (typeof RULES)[number]): boolean => {
  for (const match of recentText(source, node).matchAll(RULE_COMMENT_PATTERN)) {
    if (match[1] === rule && (match[2]?.trim().length ?? 0) > 0) return true;
  }
  return false;
};

const malformedCommentIssues = (rootDir: string, filePath: string, source: ts.SourceFile): Issue[] => {
  const issues: Issue[] = [];
  for (const match of source.text.matchAll(RULE_COMMENT_PATTERN)) {
    if ((match[2]?.trim().length ?? 0) > 0) continue;
    const pos = match.index ?? 0;
    const { line, character } = source.getLineAndCharacterOfPosition(pos);
    issues.push({
      file: toRepoRelative(rootDir, filePath),
      line: line + 1,
      column: character + 1,
      message: `Singleton effect lint comment for ${match[1]} requires "lint: ${match[1]} - <reason>".`,
    });
  }
  return issues;
};

const isHookLikeFile = (filePath: string): boolean => {
  const normalized = filePath.replaceAll("\\", "/");
  const baseName = path.basename(normalized);
  return (
    // regex: justified - parses repository source for repository analysis or contract tooling
    ((/\/hooks\/auth\//.test(normalized) || /\/hooks\/resources\//.test(normalized)) &&
      // regex: justified - parses repository source for repository analysis or contract tooling
      /^use[A-Z].*\.tsx?$/.test(baseName)) ||
    // regex: justified - parses repository source for repository analysis or contract tooling
    /\/features\/chat\/facade\//.test(normalized)
  );
};

const isServiceFile = (filePath: string): boolean => filePath.replaceAll("\\", "/").includes("/frontend/src/services/");

const canBeOwner = (filePath: string): boolean => OWNER_PATH_PATTERN.test(filePath.replaceAll("\\", "/"));

const calleeName = (node: ts.CallExpression): string | null => {
  const expression = node.expression;
  if (ts.isIdentifier(expression)) return expression.text;
  if (ts.isPropertyAccessExpression(expression)) return expression.name.text;
  return null;
};

const sideEffectKind = (node: ts.CallExpression): string | null => {
  const name = calleeName(node);
  if (name === "setInterval") return "recurring timer";
  if (name === "requestIdleCallback") return "idle lifecycle callback";
  if (name === "addEventListener") return "global listener";
  if (name === "fetch") return "streaming fetch lifecycle";
  if (name && SUBSCRIPTION_PATTERN.test(name)) return "singleton service subscription";
  return null;
};

const isAllowedByComment = (filePath: string, source: ts.SourceFile, node: ts.Node): boolean => {
  if (hasReasonedComment(source, node, "singleton-effect-exempt")) return true;
  return canBeOwner(filePath) && hasReasonedComment(source, node, "singleton-effect-owner");
};

const hookLikeEffectIssues = (rootDir: string, filePath: string, source: ts.SourceFile): Issue[] => {
  const issues: Issue[] = [];
  const visit = (node: ts.Node): void => {
    if (ts.isCallExpression(node)) {
      const kind = sideEffectKind(node);
      if (kind !== null && !isAllowedByComment(filePath, source, node)) {
        issues.push(
          issueAt(
            rootDir,
            filePath,
            source,
            node,
            `${kind} in hook-like code must be owned by a Provider/Manager/PageEffects/Facade or use a reasoned singleton-effect-exempt comment.`,
          ),
        );
      }
    }
    ts.forEachChild(node, visit);
  };
  ts.forEachChild(source, visit);
  return issues;
};

const serviceSingletonIssues = (rootDir: string, filePath: string, source: ts.SourceFile): Issue[] => {
  const issues: Issue[] = [];
  for (const statement of source.statements) {
    if (!ts.isVariableStatement(statement)) continue;
    for (const declaration of statement.declarationList.declarations) {
      const initializer = declaration.initializer;
      if (!initializer || !ts.isCallExpression(initializer)) continue;
      const name = calleeName(initializer);
      if (
        name !== null &&
        SERVICE_SINGLETON_FACTORY_PATTERN.test(name) &&
        !isAllowedByComment(filePath, source, initializer)
      ) {
        issues.push(
          issueAt(
            rootDir,
            filePath,
            source,
            initializer,
            "module-level service singleton must be owned by a Provider/Manager/PageEffects/Facade or use a reasoned singleton-effect-exempt comment.",
          ),
        );
      }
    }
  }
  return issues;
};

const checkFile = (rootDir: string, filePath: string): Issue[] => {
  const isHookLike = isHookLikeFile(filePath);
  const isService = isServiceFile(filePath);
  if ((!isHookLike && !isService) || shouldSkip(filePath)) return [];
  const source = ts.createSourceFile(filePath, fs.readFileSync(filePath, "utf8"), ts.ScriptTarget.Latest, true);
  const issues = malformedCommentIssues(rootDir, filePath, source);
  if (isHookLike) issues.push(...hookLikeEffectIssues(rootDir, filePath, source));
  if (isService) issues.push(...serviceSingletonIssues(rootDir, filePath, source));
  return issues;
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] =>
  collectRepositoryFiles([path.join(rootDir, "frontend", "src")], { extensions: [".ts", ".tsx"] }).flatMap((filePath) =>
    checkFile(rootDir, filePath),
  );

if (isCli(import.meta.url)) {
  void runCli(runCheck, "No unowned frontend singleton effects detected.");
}
