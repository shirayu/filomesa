import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";

const CHILD_PROCESS_MODULES = new Set(["child_process", "node:child_process"]);
const FORBIDDEN_APIS = new Set(["exec", "execSync", "execFile", "execFileSync", "spawn", "spawnSync", "fork"]);

type Bindings = {
  readonly named: Map<string, string>;
  readonly namespaces: Set<string>;
};

const stringLiteralText = (node: ts.Node | undefined): string | undefined =>
  node && ts.isStringLiteral(node) ? node.text : undefined;

const unwrapExpression = (expression: ts.Expression): ts.Expression => {
  if (ts.isParenthesizedExpression(expression) || ts.isAwaitExpression(expression)) {
    return unwrapExpression(expression.expression);
  }
  return expression;
};

const isChildProcessLoad = (expression: ts.Expression): boolean => {
  const candidate = unwrapExpression(expression);
  if (!ts.isCallExpression(candidate)) return false;
  const moduleName = stringLiteralText(candidate.arguments[0]);
  if (!CHILD_PROCESS_MODULES.has(moduleName ?? "")) return false;
  return (
    (ts.isIdentifier(candidate.expression) && candidate.expression.text === "require") ||
    candidate.expression.kind === ts.SyntaxKind.ImportKeyword
  );
};

const addNamedBinding = (bindings: Bindings, localName: string, apiName: string): void => {
  if (FORBIDDEN_APIS.has(apiName)) bindings.named.set(localName, apiName);
};

const collectBindingPattern = (bindings: Bindings, pattern: ts.BindingName): void => {
  if (!ts.isObjectBindingPattern(pattern)) return;
  for (const element of pattern.elements) {
    if (!ts.isBindingElement(element)) continue;
    const importedName = element.propertyName ?? element.name;
    if (ts.isIdentifier(importedName) && ts.isIdentifier(element.name)) {
      addNamedBinding(bindings, element.name.text, importedName.text);
    }
  }
};

const collectNamedImports = (bindings: Bindings, namedImports: ts.NamedImports): void => {
  for (const specifier of namedImports.elements) {
    const importedName = specifier.propertyName ?? specifier.name;
    if (ts.isIdentifier(importedName)) addNamedBinding(bindings, specifier.name.text, importedName.text);
  }
};

const collectImportDeclaration = (bindings: Bindings, declaration: ts.ImportDeclaration): void => {
  const moduleName = stringLiteralText(declaration.moduleSpecifier);
  const importClause = declaration.importClause;
  if (!CHILD_PROCESS_MODULES.has(moduleName ?? "") || !importClause) return;
  if (importClause.name) bindings.namespaces.add(importClause.name.text);
  if (!importClause.namedBindings) return;
  if (ts.isNamespaceImport(importClause.namedBindings)) {
    bindings.namespaces.add(importClause.namedBindings.name.text);
    return;
  }
  collectNamedImports(bindings, importClause.namedBindings);
};

const collectVariableDeclaration = (bindings: Bindings, declaration: ts.VariableDeclaration): void => {
  if (!declaration.initializer || !isChildProcessLoad(declaration.initializer)) return;
  if (ts.isIdentifier(declaration.name)) {
    bindings.namespaces.add(declaration.name.text);
    return;
  }
  collectBindingPattern(bindings, declaration.name);
};

const collectBindings = (sourceFile: ts.SourceFile): Bindings => {
  const bindings: Bindings = { named: new Map(), namespaces: new Set() };
  const visit = (node: ts.Node): void => {
    if (ts.isImportDeclaration(node)) collectImportDeclaration(bindings, node);
    if (ts.isVariableDeclaration(node)) collectVariableDeclaration(bindings, node);
    ts.forEachChild(node, visit);
  };
  ts.forEachChild(sourceFile, visit);
  return bindings;
};

const propertyName = (node: ts.PropertyAccessExpression | ts.ElementAccessExpression): string | undefined => {
  if (ts.isPropertyAccessExpression(node)) return node.name.text;
  return stringLiteralText(node.argumentExpression);
};

const apiFromCall = (expression: ts.Expression, bindings: Bindings): string | undefined => {
  if (ts.isIdentifier(expression)) return bindings.named.get(expression.text);

  if (ts.isPropertyAccessExpression(expression) || ts.isElementAccessExpression(expression)) {
    const apiName = propertyName(expression);
    if (!apiName || !FORBIDDEN_APIS.has(apiName)) return undefined;

    if (ts.isIdentifier(expression.expression) && bindings.namespaces.has(expression.expression.text)) return apiName;
    if (isChildProcessLoad(expression.expression)) return apiName;
  }

  return undefined;
};

const checkFile = (filePath: string, rootDir: string): Issue[] => {
  const sourceFile = ts.createSourceFile(filePath, fs.readFileSync(filePath, "utf8"), ts.ScriptTarget.Latest, true);
  const bindings = collectBindings(sourceFile);
  const issues: Issue[] = [];

  const visit = (node: ts.Node): void => {
    if (ts.isCallExpression(node)) {
      const apiName = apiFromCall(node.expression, bindings);
      if (apiName) {
        const { line, character } = sourceFile.getLineAndCharacterOfPosition(node.getStart(sourceFile));
        issues.push({
          file: path.relative(rootDir, filePath).replaceAll(path.sep, "/"),
          line: line + 1,
          column: character + 1,
          message: `External process execution via child_process.${apiName}() is forbidden.`,
        });
      }
    }
    ts.forEachChild(node, visit);
  };

  ts.forEachChild(sourceFile, visit);
  return issues;
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] =>
  collectRepositoryFiles([rootDir], {
    additionalExcludedDirectories: [".venv", ".venv-container"],
    extensions: [".ts", ".tsx"],
  }).flatMap((filePath) => checkFile(filePath, rootDir));

if (isCli(import.meta.url)) {
  void runCli(runCheck, "No forbidden child_process execution APIs found.");
}
