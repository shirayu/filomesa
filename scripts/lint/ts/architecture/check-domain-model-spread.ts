import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";

const DOMAIN_TYPE_NAMES = new Set(["Message", "ChatSession"]);
const CONTEXT_CHANGING_PROPS = new Set([
  "id",
  "parts",
  "created_at",
  "parent_chat_message_id",
  "continuation_source_message_id",
  "edited_source_message_id",
  "generation_request",
  "generation_result",
  "generation_telemetry",
]);
const ALLOW_COMMENT = "lint: domain-spread-allow -";

const isExcludedFile = (filePath: string): boolean =>
  // regex: justified - parses repository source for repository analysis or contract tooling
  /(^|[\\/])__tests__([\\/])/.test(filePath) ||
  // regex: justified - parses repository source for repository analysis or contract tooling
  /(^|[\\/])test-utils([\\/])/.test(filePath) ||
  // regex: justified - parses repository source for repository analysis or contract tooling
  /\.test\.(ts|tsx)$/.test(filePath);

const propertyName = (name: ts.PropertyName): string | null => {
  if (ts.isIdentifier(name) || ts.isStringLiteral(name) || ts.isNumericLiteral(name)) return name.text;
  return null;
};

const typeName = (node: ts.TypeNode | undefined): string | null => {
  if (!node) return null;
  if (!ts.isTypeReferenceNode(node)) return null;
  return ts.isIdentifier(node.typeName) ? node.typeName.text : node.typeName.getText();
};

const collectDomainVariables = (sourceFile: ts.SourceFile): Set<string> => {
  const variables = new Set<string>();
  const visit = (node: ts.Node) => {
    if (ts.isParameter(node) && ts.isIdentifier(node.name) && DOMAIN_TYPE_NAMES.has(typeName(node.type) ?? "")) {
      variables.add(node.name.text);
    }
    if (
      ts.isVariableDeclaration(node) &&
      ts.isIdentifier(node.name) &&
      DOMAIN_TYPE_NAMES.has(typeName(node.type) ?? "")
    ) {
      variables.add(node.name.text);
    }
    ts.forEachChild(node, visit);
  };
  ts.forEachChild(sourceFile, visit);
  return variables;
};

const hasAllowComment = (sourceFile: ts.SourceFile, node: ts.Node): boolean => {
  const sourceText = sourceFile.getFullText();
  const hasReasonedMarker = (text: string): boolean => {
    const markerIndex = text.lastIndexOf(ALLOW_COMMENT);
    if (markerIndex === -1) return false;
    return (
      text
        .slice(markerIndex + ALLOW_COMMENT.length)
        // regex: justified - parses repository source for repository analysis or contract tooling
        .split(/\r?\n/, 1)[0]
        .trim().length > 0
    );
  };
  const comments = ts.getLeadingCommentRanges(sourceText, node.getFullStart()) ?? [];
  if (
    comments.some((comment) => {
      const text = sourceText.slice(comment.pos, comment.end);
      return hasReasonedMarker(text);
    })
  ) {
    return true;
  }

  const precedingText = sourceText.slice(Math.max(0, node.getStart() - 250), node.getStart());
  return hasReasonedMarker(precedingText);
};

const isDomainSpreadExpression = (expression: ts.Expression, domainVariables: Set<string>): boolean => {
  if (ts.isIdentifier(expression)) {
    // regex: justified - parses repository source for repository analysis or contract tooling
    return domainVariables.has(expression.text) || /message|session/i.test(expression.text);
  }
  if (ts.isPropertyAccessExpression(expression)) {
    return propertyName(expression.name) === "message" || propertyName(expression.name) === "session";
  }
  return false;
};

const changedDomainProps = (node: ts.ObjectLiteralExpression): string[] => {
  const props: string[] = [];
  for (const prop of node.properties) {
    if (!ts.isPropertyAssignment(prop) && !ts.isShorthandPropertyAssignment(prop)) continue;
    const name = propertyName(prop.name);
    if (name && CONTEXT_CHANGING_PROPS.has(name)) props.push(name);
  }
  return props;
};

const reportIssue = (
  issues: Issue[],
  rootDir: string,
  sourceFile: ts.SourceFile,
  filePath: string,
  node: ts.Node,
  changedProps: string[],
) => {
  const { line, character } = sourceFile.getLineAndCharacterOfPosition(node.getStart());
  issues.push({
    file: path.relative(rootDir, filePath),
    line: line + 1,
    column: character + 1,
    message: `Do not create a domain object with direct spread and ${changedProps.join(
      ", ",
    )}; use a whitelist builder such as buildEditedSiblingMessage(), or add "${ALLOW_COMMENT} <reason>" for same-context clones.`,
  });
};

const checkFile = (rootDir: string, filePath: string): Issue[] => {
  if (isExcludedFile(filePath)) return [];
  const content = fs.readFileSync(filePath, "utf8");
  const sourceFile = ts.createSourceFile(filePath, content, ts.ScriptTarget.Latest, true);
  const domainVariables = collectDomainVariables(sourceFile);
  const issues: Issue[] = [];

  const visit = (node: ts.Node) => {
    if (ts.isObjectLiteralExpression(node)) {
      const spread = node.properties.find(
        (prop): prop is ts.SpreadAssignment =>
          ts.isSpreadAssignment(prop) && isDomainSpreadExpression(prop.expression, domainVariables),
      );
      const changedProps = spread ? changedDomainProps(node) : [];
      if (spread && changedProps.length > 0 && !hasAllowComment(sourceFile, node)) {
        reportIssue(issues, rootDir, sourceFile, filePath, spread, changedProps);
      }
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
  void runCli(runCheck, "No unsafe domain model spread detected.");
}
