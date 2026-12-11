import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";

const EXEMPT_ANNOTATION = "lint: raw-api-call-exempt -";

const toRepoRelative = (rootDir: string, filePath: string): string =>
  // regex: justified - parses repository source for repository analysis or contract tooling
  path.relative(rootDir, filePath).replace(/\\/g, "/");

const isExcludedFile = (filePath: string): boolean =>
  // regex: justified - parses repository source for repository analysis or contract tooling
  /(^|[\\/])__tests__([\\/])/.test(filePath) ||
  // regex: justified - parses repository source for repository analysis or contract tooling
  /\.(test|spec)\.(ts|tsx)$/.test(filePath) ||
  // regex: justified - parses repository source for repository analysis or contract tooling
  /\.gen\.(ts|tsx)$/.test(filePath);

const expressionTextContainsApiEndpoint = (node: ts.Node): boolean => {
  const text = node.getText();
  // regex: justified - parses repository source for repository analysis or contract tooling
  return (
    text.includes("/api/") || text.includes("/auth/") || text.includes("getApiBaseUrl(") || text.includes("_ENDPOINT")
  );
};

const collectApiUrlIdentifiers = (sourceFile: ts.SourceFile): ReadonlySet<string> => {
  const identifiers = new Set<string>();
  const visit = (node: ts.Node) => {
    if (ts.isVariableDeclaration(node) && ts.isIdentifier(node.name) && node.initializer) {
      if (expressionTextContainsApiEndpoint(node.initializer)) {
        identifiers.add(node.name.text);
      }
    }
    ts.forEachChild(node, visit);
  };
  ts.forEachChild(sourceFile, visit);
  return identifiers;
};

const callExpressionName = (node: ts.CallExpression): "fetch" | "navigator.sendBeacon" | null => {
  if (ts.isIdentifier(node.expression) && node.expression.text === "fetch") return "fetch";
  if (
    ts.isPropertyAccessExpression(node.expression) &&
    node.expression.name.text === "sendBeacon" &&
    ts.isIdentifier(node.expression.expression) &&
    node.expression.expression.text === "navigator"
  ) {
    return "navigator.sendBeacon";
  }
  return null;
};

const isApiArgument = (node: ts.Expression | undefined, apiUrlIdentifiers: ReadonlySet<string>): boolean => {
  if (!node) return false;
  if (ts.isIdentifier(node) && apiUrlIdentifiers.has(node.text)) return true;
  return expressionTextContainsApiEndpoint(node);
};

const hasExemptAnnotation = (source: string, sourceFile: ts.SourceFile, node: ts.Node): boolean => {
  const { line } = sourceFile.getLineAndCharacterOfPosition(node.getStart());
  // regex: justified - parses repository source for repository analysis or contract tooling
  const lines = source.split(/\r?\n/);
  const currentLine = lines[line] ?? "";
  const previousLine = line > 0 ? (lines[line - 1] ?? "") : "";
  return currentLine.includes(EXEMPT_ANNOTATION) || previousLine.includes(EXEMPT_ANNOTATION);
};

const reportRawApiCall = (
  issues: Issue[],
  rootDir: string,
  sourceFile: ts.SourceFile,
  filePath: string,
  node: ts.CallExpression,
  callName: string,
) => {
  const { line, character } = sourceFile.getLineAndCharacterOfPosition(node.expression.getStart());
  issues.push({
    file: toRepoRelative(rootDir, filePath),
    line: line + 1,
    column: character + 1,
    message: `${callName} must not call API endpoints directly; use the generated SDK or add a line-level raw-api-call exemption for documented transport behavior the SDK cannot express.`,
  });
};

const checkFile = (rootDir: string, filePath: string): Issue[] => {
  if (isExcludedFile(filePath)) return [];

  const source = fs.readFileSync(filePath, "utf8");
  const sourceFile = ts.createSourceFile(filePath, source, ts.ScriptTarget.Latest, true);
  const apiUrlIdentifiers = collectApiUrlIdentifiers(sourceFile);
  const issues: Issue[] = [];

  const visit = (node: ts.Node) => {
    if (ts.isCallExpression(node)) {
      const callName = callExpressionName(node);
      if (
        callName &&
        isApiArgument(node.arguments[0], apiUrlIdentifiers) &&
        !hasExemptAnnotation(source, sourceFile, node)
      ) {
        reportRawApiCall(issues, rootDir, sourceFile, filePath, node, callName);
      }
    }
    ts.forEachChild(node, visit);
  };
  ts.forEachChild(sourceFile, visit);
  return issues;
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] => {
  const targetDir = path.join(rootDir, "frontend", "src");
  return collectRepositoryFiles([targetDir], { extensions: [".ts", ".tsx"] }).flatMap((file) =>
    checkFile(rootDir, file),
  );
};

if (isCli(import.meta.url)) {
  void runCli(runCheck, "No raw API call violations detected.");
}
