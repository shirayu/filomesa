import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";

const isTestFile = (filePath: string): boolean =>
  filePath.includes(`${path.sep}__tests__${path.sep}`) ||
  // regex: justified - parses repository source for repository analysis or contract tooling
  /\.(?:test|spec)\.[cm]?[jt]sx?$/.test(filePath) ||
  // regex: justified - parses repository source for repository analysis or contract tooling
  /\.testUtils\.[cm]?[jt]sx?$/.test(filePath);

const jsxElementName = (name: ts.JsxTagNameExpression): string | null => {
  if (ts.isIdentifier(name)) return name.text;
  if (ts.isPropertyAccessExpression(name)) return name.name.text;
  return null;
};

const isButtonElement = (name: string | null): boolean =>
  name === "button" || name === "Button" || Boolean(name?.endsWith("Button"));

const propertyNameText = (name: ts.PropertyName): string | null => {
  if (ts.isIdentifier(name) || ts.isStringLiteral(name) || ts.isNumericLiteral(name)) return name.text;
  return null;
};

const isDirectNavigateCall = (expression: ts.Expression): boolean =>
  (ts.isIdentifier(expression) && expression.text === "navigate") ||
  (ts.isPropertyAccessExpression(expression) && expression.name.text === "navigate");

const getCalledHandlerName = (expression: ts.Expression): string | null => {
  if (ts.isIdentifier(expression)) return expression.text;
  if (ts.isPropertyAccessExpression(expression) && ts.isIdentifier(expression.expression)) {
    return `${expression.expression.text}.${expression.name.text}`;
  }
  return null;
};

const callExpressionNavigates = (
  node: ts.CallExpression,
  handlers: Map<string, ts.FunctionLikeDeclaration>,
  seenHandlers: Set<string>,
): boolean => {
  if (isDirectNavigateCall(node.expression)) return true;
  const handlerName = getCalledHandlerName(node.expression);
  const handler = handlerName ? handlers.get(handlerName) : undefined;
  if (!handlerName || !handler || seenHandlers.has(handlerName)) return false;
  seenHandlers.add(handlerName);
  const navigates = containsNavigateCall(handler, handlers, seenHandlers);
  seenHandlers.delete(handlerName);
  return navigates;
};

const containsNavigateCall = (
  node: ts.Node,
  handlers: Map<string, ts.FunctionLikeDeclaration> = new Map(),
  seenHandlers: Set<string> = new Set(),
): boolean => {
  let found = false;
  const visit = (child: ts.Node) => {
    if (ts.isCallExpression(child) && callExpressionNavigates(child, handlers, seenHandlers)) {
      found = true;
      return;
    }
    if (!found) ts.forEachChild(child, visit);
  };
  const declarationName = ts.isExpression(node) ? undefined : ts.getNameOfDeclaration(node as ts.Declaration);
  const nodeName = declarationName && ts.isIdentifier(declarationName) ? declarationName.text : null;
  if (nodeName) seenHandlers.add(nodeName);
  visit(node);
  if (nodeName) seenHandlers.delete(nodeName);
  return found;
};

const collectFunctionHandler = (
  node: ts.VariableDeclaration,
  handlers: Map<string, ts.FunctionLikeDeclaration>,
): boolean => {
  if (!ts.isIdentifier(node.name) || !node.initializer) return false;
  if (!ts.isArrowFunction(node.initializer) && !ts.isFunctionExpression(node.initializer)) return false;
  handlers.set(node.name.text, node.initializer);
  return true;
};

const collectObjectHandlers = (
  node: ts.VariableDeclaration,
  handlers: Map<string, ts.FunctionLikeDeclaration>,
): void => {
  if (!ts.isIdentifier(node.name) || !node.initializer || !ts.isObjectLiteralExpression(node.initializer)) return;
  for (const property of node.initializer.properties) {
    if (ts.isPropertyAssignment(property)) {
      const name = propertyNameText(property.name);
      if (name && (ts.isArrowFunction(property.initializer) || ts.isFunctionExpression(property.initializer))) {
        handlers.set(`${node.name.text}.${name}`, property.initializer);
      }
    } else if (ts.isMethodDeclaration(property)) {
      const name = propertyNameText(property.name);
      if (name) {
        handlers.set(`${node.name.text}.${name}`, property);
      }
    }
  }
};

const collectLocalHandlers = (sourceFile: ts.SourceFile): Map<string, ts.FunctionLikeDeclaration> => {
  const handlers = new Map<string, ts.FunctionLikeDeclaration>();
  const visit = (node: ts.Node) => {
    if (ts.isFunctionDeclaration(node) && node.name && node.body) {
      handlers.set(node.name.text, node);
    } else if (ts.isVariableDeclaration(node) && !collectFunctionHandler(node, handlers)) {
      collectObjectHandlers(node, handlers);
    }
    ts.forEachChild(node, visit);
  };
  visit(sourceFile);
  return handlers;
};

const onClickNavigates = (attribute: ts.JsxAttribute, handlers: Map<string, ts.FunctionLikeDeclaration>): boolean => {
  const initializer = attribute.initializer;
  if (!initializer || !ts.isJsxExpression(initializer) || !initializer.expression) return false;
  const expression = initializer.expression;
  if (ts.isIdentifier(expression)) {
    const handler = handlers.get(expression.text);
    return handler ? containsNavigateCall(handler, handlers) : false;
  }
  return containsNavigateCall(expression, handlers);
};

const getJsxAttribute = (
  node: ts.JsxOpeningElement | ts.JsxSelfClosingElement,
  sourceFile: ts.SourceFile,
  name: string,
) =>
  node.attributes.properties.find(
    (property): property is ts.JsxAttribute =>
      ts.isJsxAttribute(property) && property.name.getText(sourceFile) === name,
  );

const hasRoleButton = (node: ts.JsxOpeningElement | ts.JsxSelfClosingElement, sourceFile: ts.SourceFile): boolean => {
  const role = getJsxAttribute(node, sourceFile, "role");
  return Boolean(role?.initializer && ts.isStringLiteral(role.initializer) && role.initializer.text === "button");
};

const isNavigationItemArrayType = (type: ts.TypeNode): boolean => {
  if (ts.isArrayTypeNode(type)) {
    return type.elementType.getText() === "NavigationItem";
  }
  if (ts.isTypeReferenceNode(type)) {
    const typeName = type.typeName.getText();
    return (
      (typeName === "Array" || typeName === "ReadonlyArray") &&
      (type.typeArguments?.some((argument) => argument.getText() === "NavigationItem") ?? false)
    );
  }
  return false;
};

const isInsideNavigationItemArray = (node: ts.Node): boolean => {
  let current: ts.Node | undefined = node.parent;
  while (current) {
    if (ts.isVariableDeclaration(current) && current.type && isNavigationItemArrayType(current.type)) {
      return true;
    }
    current = current.parent;
  }
  return false;
};

const checkNavigationItemObject = (node: ts.ObjectLiteralExpression, sourceFile: ts.SourceFile, rootDir: string) => {
  if (!isInsideNavigationItemArray(node)) return null;
  const names = new Set<string>();
  for (const property of node.properties) {
    if (ts.isPropertyAssignment(property) || ts.isShorthandPropertyAssignment(property)) {
      const name = propertyNameText(property.name);
      if (name) names.add(name);
    }
  }
  if (!names.has("label") || !names.has("icon") || !names.has("onClick") || names.has("href")) {
    return null;
  }
  const { line, character } = sourceFile.getLineAndCharacterOfPosition(node.getStart(sourceFile));
  return {
    file: path.relative(rootDir, sourceFile.fileName),
    line: line + 1,
    column: character + 1,
    message:
      "NavigationItem entries with click behavior must include href so sidebar/menu navigation renders as a real link.",
  };
};

const checkJsxNavigationIssue = (
  node: ts.JsxOpeningElement | ts.JsxSelfClosingElement,
  sourceFile: ts.SourceFile,
  rootDir: string,
  handlers: Map<string, ts.FunctionLikeDeclaration>,
): Issue | null => {
  if (!isButtonElement(jsxElementName(node.tagName)) && !hasRoleButton(node, sourceFile)) return null;
  const onClick = getJsxAttribute(node, sourceFile, "onClick");
  if (!onClick || !onClickNavigates(onClick, handlers)) return null;
  const { line, character } = sourceFile.getLineAndCharacterOfPosition(onClick.getStart(sourceFile));
  return {
    file: path.relative(rootDir, sourceFile.fileName),
    line: line + 1,
    column: character + 1,
    message:
      "Navigation must use Link or an anchor with a real URL so middle-click and modified-click work. Use Button asChild when button styling is needed.",
  };
};

const checkFile = (filePath: string, rootDir: string): Issue[] => {
  const sourceFile = ts.createSourceFile(
    filePath,
    fs.readFileSync(filePath, "utf8"),
    ts.ScriptTarget.Latest,
    true,
    filePath.endsWith(".tsx") ? ts.ScriptKind.TSX : ts.ScriptKind.TS,
  );
  const handlers = collectLocalHandlers(sourceFile);
  const issues: Issue[] = [];

  const visit = (node: ts.Node) => {
    if (ts.isJsxOpeningElement(node) || ts.isJsxSelfClosingElement(node)) {
      const issue = checkJsxNavigationIssue(node, sourceFile, rootDir, handlers);
      if (issue) {
        issues.push(issue);
      }
    } else if (ts.isObjectLiteralExpression(node)) {
      const issue = checkNavigationItemObject(node, sourceFile, rootDir);
      if (issue) {
        issues.push(issue);
      }
    }
    ts.forEachChild(node, visit);
  };
  visit(sourceFile);
  return issues;
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] => {
  const sourceDir = path.join(rootDir, "frontend", "src");
  return collectRepositoryFiles([sourceDir], {
    extensions: [".ts", ".tsx"],
    includeFile: (filePath) => !isTestFile(filePath),
  }).flatMap((filePath) => checkFile(filePath, rootDir));
};

if (isCli(import.meta.url)) {
  void runCli(runCheck, "Navigation controls use links.");
}
