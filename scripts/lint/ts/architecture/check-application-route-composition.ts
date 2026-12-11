import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";

const APP_ROUTES_PATH = path.join("frontend", "src", "AppRoutes.tsx");

const tagName = (node: ts.Node): string => (ts.isIdentifier(node) ? node.text : node.getText());

const isCompositionMap = (node: ts.Node): boolean =>
  ts.isCallExpression(node) &&
  node.arguments.length === 1 &&
  ts.isPropertyAccessExpression(node.expression) &&
  node.expression.name.text === "map" &&
  ts.isIdentifier(node.expression.expression) &&
  node.expression.expression.text === "APPLICATION_ROUTE_COMPOSITION";

const hasLiteralPath = (attribute: ts.JsxAttribute): boolean => {
  if (attribute.name.getText() !== "path") return false;
  if (!attribute.initializer || ts.isStringLiteral(attribute.initializer)) return true;
  return (
    ts.isJsxExpression(attribute.initializer) &&
    (!attribute.initializer.expression || ts.isStringLiteral(attribute.initializer.expression))
  );
};

const issue = (rootDir: string, source: ts.SourceFile, node: ts.Node, message: string): Issue => {
  const position = source.getLineAndCharacterOfPosition(node.getStart(source));
  return {
    file: path.relative(rootDir, source.fileName).replaceAll(path.sep, "/"),
    line: position.line + 1,
    column: position.character + 1,
    message,
  };
};

export const checkSource = (rootDir: string, filePath: string, sourceText: string): Issue[] => {
  const source = ts.createSourceFile(filePath, sourceText, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
  const routes: Array<{ node: ts.Node; insideComposition: boolean }> = [];

  const visit = (node: ts.Node, insideComposition: boolean): void => {
    const isRoute =
      (ts.isJsxElement(node) && tagName(node.openingElement.tagName) === "Route") ||
      (ts.isJsxSelfClosingElement(node) && tagName(node.tagName) === "Route");
    if (isRoute) routes.push({ node, insideComposition });
    const nextInsideComposition = insideComposition || isCompositionMap(node);
    ts.forEachChild(node, (child) => visit(child, nextInsideComposition));
  };
  visit(source, false);

  const issues: Issue[] = [];
  if (routes.length !== 1) {
    issues.push(issue(rootDir, source, source, `expected one Route registration, found ${routes.length}`));
  }
  for (const route of routes) {
    if (!route.insideComposition) {
      issues.push(
        issue(rootDir, source, route.node, "Route registration must be inside APPLICATION_ROUTE_COMPOSITION.map"),
      );
    }
    const attributes = ts.isJsxElement(route.node)
      ? route.node.openingElement.attributes.properties
      : ts.isJsxSelfClosingElement(route.node)
        ? route.node.attributes.properties
        : [];
    if (attributes.some((attribute) => ts.isJsxAttribute(attribute) && hasLiteralPath(attribute))) {
      issues.push(
        issue(rootDir, source, route.node, "Route registration must receive path from the composition callback"),
      );
    }
  }
  return issues;
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] => {
  const filePath = path.join(rootDir, APP_ROUTES_PATH);
  return checkSource(rootDir, filePath, fs.readFileSync(filePath, "utf8"));
};

if (isCli(import.meta.url)) {
  void runCli(runCheck, "Application routes use one closed composition registration boundary.");
}
