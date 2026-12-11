import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";

const FRONTEND_SOURCE_DIR = path.join("frontend", "src");
const APP_FILE = path.join(FRONTEND_SOURCE_DIR, "App.tsx");
const PROVIDER_MODULE = path.join(FRONTEND_SOURCE_DIR, "services", "CrossTabEventProvider");
const PROVIDER_EXPORT = "CrossTabEventProvider";
// regex: justified - parses repository source for repository analysis or contract tooling
const TEST_FILE_PATTERN = /(^|[/\\])__tests__([/\\])|\.(?:test|spec|stories)\.tsx?$/;

type ProviderBinding =
  | { readonly kind: "identifier"; readonly localName: string }
  | { readonly kind: "namespace"; readonly localName: string };

const toRepoRelative = (rootDir: string, filePath: string): string =>
  path.relative(rootDir, filePath).replaceAll(path.sep, "/");

// regex: justified - parses repository source for repository analysis or contract tooling
const withoutTypeScriptExtension = (filePath: string): string => filePath.replace(/\.(?:ts|tsx)$/, "");

const moduleTarget = (rootDir: string, fromFile: string, moduleSpecifier: string): string | null => {
  if (moduleSpecifier.startsWith("@/")) {
    return path.join(rootDir, FRONTEND_SOURCE_DIR, moduleSpecifier.slice(2));
  }
  if (moduleSpecifier.startsWith(".")) {
    return path.resolve(path.dirname(fromFile), moduleSpecifier);
  }
  return null;
};

const targetsProviderModule = (rootDir: string, fromFile: string, moduleSpecifier: string): boolean => {
  const target = moduleTarget(rootDir, fromFile, moduleSpecifier);
  if (!target) return false;
  const providerModule = path.join(rootDir, PROVIDER_MODULE);
  return withoutTypeScriptExtension(path.normalize(target)) === path.normalize(providerModule);
};

const issueAt = (rootDir: string, source: ts.SourceFile, node: ts.Node, message: string): Issue => {
  const { line, character } = source.getLineAndCharacterOfPosition(node.getStart(source));
  return {
    file: toRepoRelative(rootDir, source.fileName),
    line: line + 1,
    column: character + 1,
    message,
  };
};

const appIssue = (message: string): Issue => ({ file: APP_FILE.replaceAll(path.sep, "/"), message });

const providerModuleSpecifier = (node: ts.ImportDeclaration | ts.ExportDeclaration): string | null =>
  node.moduleSpecifier && ts.isStringLiteral(node.moduleSpecifier) ? node.moduleSpecifier.text : null;

const providerBindingsFromImport = (node: ts.ImportDeclaration): ProviderBinding[] => {
  const importClause = node.importClause;
  if (!importClause || importClause.isTypeOnly || !importClause.namedBindings) return [];

  if (ts.isNamespaceImport(importClause.namedBindings)) {
    return [{ kind: "namespace", localName: importClause.namedBindings.name.text }];
  }

  return importClause.namedBindings.elements.flatMap((element) => {
    if (element.isTypeOnly || (element.propertyName ?? element.name).text !== PROVIDER_EXPORT) return [];
    return [{ kind: "identifier" as const, localName: element.name.text }];
  });
};

const appProviderBindings = (rootDir: string, source: ts.SourceFile): ProviderBinding[] => {
  const bindings: ProviderBinding[] = [];
  for (const statement of source.statements) {
    if (!ts.isImportDeclaration(statement)) continue;
    const specifier = providerModuleSpecifier(statement);
    if (!specifier || !targetsProviderModule(rootDir, source.fileName, specifier)) continue;
    bindings.push(...providerBindingsFromImport(statement));
  }
  return bindings;
};

const appProviderImportCount = (rootDir: string, source: ts.SourceFile): number =>
  source.statements.filter((statement) => {
    if (!ts.isImportDeclaration(statement)) return false;
    const specifier = providerModuleSpecifier(statement);
    return specifier !== null && targetsProviderModule(rootDir, source.fileName, specifier);
  }).length;

const isProviderTag = (tagName: ts.JsxTagNameExpression, bindings: readonly ProviderBinding[]): boolean =>
  bindings.some((binding) => {
    if (binding.kind === "identifier") {
      return ts.isIdentifier(tagName) && tagName.text === binding.localName;
    }
    return (
      ts.isPropertyAccessExpression(tagName) &&
      ts.isIdentifier(tagName.expression) &&
      tagName.expression.text === binding.localName &&
      tagName.name.text === PROVIDER_EXPORT
    );
  });

const appProviderElementCount = (source: ts.SourceFile, bindings: readonly ProviderBinding[]): number => {
  let count = 0;
  const visit = (node: ts.Node): void => {
    if ((ts.isJsxOpeningElement(node) || ts.isJsxSelfClosingElement(node)) && isProviderTag(node.tagName, bindings)) {
      count += 1;
    }
    ts.forEachChild(node, visit);
  };
  visit(source);
  return count;
};

const dynamicProviderImport = (rootDir: string, source: ts.SourceFile, node: ts.Node): ts.CallExpression | null => {
  if (
    !ts.isCallExpression(node) ||
    node.expression.kind !== ts.SyntaxKind.ImportKeyword ||
    node.arguments.length !== 1
  ) {
    return null;
  }
  const [argument] = node.arguments;
  if (!argument || !ts.isStringLiteral(argument)) return null;
  return targetsProviderModule(rootDir, source.fileName, argument.text) ? node : null;
};

const checkForbiddenProviderEdges = (rootDir: string, source: ts.SourceFile, isApp: boolean): Issue[] => {
  const issues: Issue[] = [];
  const visit = (node: ts.Node): void => {
    if (ts.isImportDeclaration(node)) {
      const specifier = providerModuleSpecifier(node);
      if (specifier && targetsProviderModule(rootDir, source.fileName, specifier) && !isApp) {
        issues.push(
          issueAt(rootDir, source, node, `Only ${APP_FILE.replaceAll(path.sep, "/")} may import ${PROVIDER_EXPORT}.`),
        );
      }
    }

    if (ts.isExportDeclaration(node)) {
      const specifier = providerModuleSpecifier(node);
      if (specifier && targetsProviderModule(rootDir, source.fileName, specifier)) {
        issues.push(
          issueAt(
            rootDir,
            source,
            node,
            `${PROVIDER_EXPORT} must not be re-exported; ${APP_FILE.replaceAll(path.sep, "/")} owns the direct import.`,
          ),
        );
      }
    }

    const dynamicImport = dynamicProviderImport(rootDir, source, node);
    if (dynamicImport) {
      issues.push(
        issueAt(
          rootDir,
          source,
          dynamicImport,
          `${PROVIDER_EXPORT} must not be dynamically imported; ${APP_FILE.replaceAll(path.sep, "/")} owns the static composition.`,
        ),
      );
    }
    ts.forEachChild(node, visit);
  };
  visit(source);
  return issues;
};

const parseSource = (filePath: string): ts.SourceFile =>
  ts.createSourceFile(filePath, fs.readFileSync(filePath, "utf8"), ts.ScriptTarget.Latest, true);

const checkApp = (rootDir: string, appPath: string): Issue[] => {
  if (!fs.existsSync(appPath)) {
    return [appIssue("App.tsx must exist and own the app-global CrossTabEventProvider composition.")];
  }

  const source = parseSource(appPath);
  const bindings = appProviderBindings(rootDir, source);
  const importCount = appProviderImportCount(rootDir, source);
  const issues = checkForbiddenProviderEdges(rootDir, source, true);

  if (importCount !== 1 || bindings.length !== 1) {
    issues.push(appIssue("App.tsx must import CrossTabEventProvider exactly once from the canonical Provider module."));
  }

  const elementCount = appProviderElementCount(source, bindings);
  if (elementCount !== 1) {
    issues.push(appIssue(`App.tsx must render exactly one CrossTabEventProvider; found ${elementCount}.`));
  }
  return issues;
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] => {
  const sourceDir = path.join(rootDir, FRONTEND_SOURCE_DIR);
  if (!fs.existsSync(sourceDir)) return [];

  const appPath = path.join(rootDir, APP_FILE);
  const issues = checkApp(rootDir, appPath);
  const productionFiles = collectRepositoryFiles([sourceDir], { extensions: [".ts", ".tsx"] });
  for (const filePath of productionFiles) {
    if (filePath === appPath || TEST_FILE_PATTERN.test(filePath)) continue;
    issues.push(...checkForbiddenProviderEdges(rootDir, parseSource(filePath), false));
  }
  return issues;
};

if (isCli(import.meta.url)) {
  void runCli(runCheck, "CrossTabEventProvider composition is owned exactly once by App.tsx.");
}
