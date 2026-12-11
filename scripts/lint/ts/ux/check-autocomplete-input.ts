import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";

const TARGET_TYPES = new Set(["password", "email"]);

const issues: Issue[] = [];
let currentRootDir = process.cwd();

const isExcludedPath = (filePath: string): boolean => {
  // regex: justified - parses repository source for repository analysis or contract tooling
  const rel = path.relative(currentRootDir, filePath).replace(/\\/g, "/");
  return rel.startsWith("frontend/src/types/api");
};

const getJsxAttributes = (node: ts.JsxOpeningElement | ts.JsxSelfClosingElement): ts.JsxAttributes => {
  return node.attributes;
};

const getStringAttributeValue = (attrs: ts.JsxAttributes, name: string): string | undefined => {
  for (const attr of attrs.properties) {
    if (!ts.isJsxAttribute(attr)) continue;
    if (!ts.isIdentifier(attr.name) || attr.name.text !== name) continue;
    if (!attr.initializer) continue;
    if (ts.isStringLiteral(attr.initializer)) return attr.initializer.text;
    if (
      ts.isJsxExpression(attr.initializer) &&
      attr.initializer.expression &&
      ts.isStringLiteral(attr.initializer.expression)
    ) {
      return attr.initializer.expression.text;
    }
  }
  return undefined;
};

const hasAttribute = (attrs: ts.JsxAttributes, name: string): boolean => {
  return attrs.properties.some(
    (attr) => ts.isJsxAttribute(attr) && ts.isIdentifier(attr.name) && attr.name.text === name,
  );
};

const checkJsxElement = (
  node: ts.JsxOpeningElement | ts.JsxSelfClosingElement,
  sourceFile: ts.SourceFile,
  filePath: string,
): void => {
  const attrs = getJsxAttributes(node);
  const typeValue = getStringAttributeValue(attrs, "type");
  if (!typeValue || !TARGET_TYPES.has(typeValue)) return;
  if (hasAttribute(attrs, "autoComplete")) return;

  const { line, character } = sourceFile.getLineAndCharacterOfPosition(node.getStart());
  const tagName = ts.isJsxOpeningElement(node) ? node.tagName.getText(sourceFile) : node.tagName.getText(sourceFile);
  const hint =
    typeValue === "email"
      ? 'Hint: add autoComplete="email" or autoComplete="off"'
      : 'Hint: add autoComplete="current-password", "new-password", or "off"';

  issues.push({
    file: path.relative(currentRootDir, filePath),
    line: line + 1,
    column: character + 1,
    message: `<${tagName} type="${typeValue}"> is missing autoComplete attribute.\n  ${hint}`,
  });
};

const checkFile = (filePath: string): void => {
  if (isExcludedPath(filePath)) return;

  const content = fs.readFileSync(filePath, "utf8");
  const sourceFile = ts.createSourceFile(filePath, content, ts.ScriptTarget.Latest, true);

  const visit = (node: ts.Node): void => {
    if (ts.isJsxSelfClosingElement(node) || ts.isJsxOpeningElement(node)) {
      checkJsxElement(node, sourceFile, filePath);
    }
    ts.forEachChild(node, visit);
  };

  ts.forEachChild(sourceFile, visit);
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] => {
  issues.splice(0, issues.length);
  currentRootDir = rootDir;
  const targetDir = path.join(rootDir, "frontend", "src");

  const files = collectRepositoryFiles([targetDir], {
    extensions: [".tsx"],
    includeFile: (filePath) => !filePath.endsWith(".test.tsx"),
  });
  for (const file of files) {
    checkFile(file);
  }

  return issues;
};

if (isCli(import.meta.url)) {
  void runCli(runCheck, "No autoComplete violations detected in frontend code.");
}
