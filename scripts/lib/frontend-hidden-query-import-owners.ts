import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";

export const normalizeFilePath = (filePath: string): string => path.normalize(filePath);

export const collectLocalQueryHookNames = (
  source: ts.SourceFile,
  queryHookNames: ReadonlySet<string>,
): ReadonlySet<string> => {
  const names = new Set(queryHookNames);
  source.statements.forEach((statement) => {
    if (!ts.isImportDeclaration(statement)) return;
    const namedBindings = statement.importClause?.namedBindings;
    if (!namedBindings || !ts.isNamedImports(namedBindings)) return;
    namedBindings.elements.forEach((element) => {
      const importedName = element.propertyName?.text ?? element.name.text;
      if (queryHookNames.has(importedName)) names.add(element.name.text);
    });
  });
  return names;
};

// regex: justified - parses repository source for repository analysis or contract tooling
const isComponentName = (name: string): boolean => /^[A-Z]/.test(name);

type UngatedQueryDetector = (
  source: ts.SourceFile,
  node: ts.FunctionLikeDeclarationBase,
  queryHookNames: ReadonlySet<string>,
) => boolean;

const ungatedQueryOwnerVariableNames = (
  source: ts.SourceFile,
  node: ts.VariableStatement,
  queryHookNames: ReadonlySet<string>,
  hasUngatedQuery: UngatedQueryDetector,
): string[] =>
  node.declarationList.declarations.flatMap((declaration) => {
    if (
      !ts.isIdentifier(declaration.name) ||
      !isComponentName(declaration.name.text) ||
      !declaration.initializer ||
      !ts.isFunctionLike(declaration.initializer)
    ) {
      return [];
    }
    return hasUngatedQuery(source, declaration.initializer, queryHookNames) ? [declaration.name.text] : [];
  });

export const collectUngatedQueryOwnerComponents = (
  source: ts.SourceFile,
  queryHookNames: ReadonlySet<string>,
  hasUngatedQuery: UngatedQueryDetector,
): ReadonlySet<string> => {
  const names = new Set<string>();
  const visit = (node: ts.Node): void => {
    if (ts.isFunctionDeclaration(node)) {
      if (node.name && isComponentName(node.name.text) && node.body && hasUngatedQuery(source, node, queryHookNames)) {
        names.add(node.name.text);
      }
      return;
    }
    if (ts.isVariableStatement(node)) {
      for (const name of ungatedQueryOwnerVariableNames(source, node, queryHookNames, hasUngatedQuery)) {
        names.add(name);
      }
      return;
    }
    ts.forEachChild(node, visit);
  };
  ts.forEachChild(source, visit);
  return names;
};

const hasModifierKind = (modifiers: ts.NodeArray<ts.ModifierLike> | undefined, kind: ts.SyntaxKind): boolean =>
  modifiers?.some((modifier) => modifier.kind === kind) ?? false;

const exportedUngatedFunctionOwnerNames = (
  source: ts.SourceFile,
  statement: ts.FunctionDeclaration,
  localUngatedComponentNames: ReadonlySet<string>,
  queryHookNames: ReadonlySet<string>,
  hasUngatedQuery: UngatedQueryDetector,
): string[] => {
  const isExported = hasModifierKind(statement.modifiers, ts.SyntaxKind.ExportKeyword);
  const isDefault = hasModifierKind(statement.modifiers, ts.SyntaxKind.DefaultKeyword);
  if (!isExported) return [];
  if (statement.name) {
    if (!localUngatedComponentNames.has(statement.name.text)) return [];
    const names = [statement.name.text];
    if (isDefault) names.push("default");
    return names;
  }
  return isDefault && statement.body && hasUngatedQuery(source, statement, queryHookNames) ? ["default"] : [];
};

const exportedUngatedVariableOwnerNames = (
  statement: ts.VariableStatement,
  localUngatedComponentNames: ReadonlySet<string>,
): string[] => {
  if (!hasModifierKind(statement.modifiers, ts.SyntaxKind.ExportKeyword)) return [];
  return statement.declarationList.declarations.flatMap((declaration) =>
    ts.isIdentifier(declaration.name) && localUngatedComponentNames.has(declaration.name.text)
      ? [declaration.name.text]
      : [],
  );
};

const exportedUngatedNamedExportOwnerNames = (
  statement: ts.ExportDeclaration,
  localUngatedComponentNames: ReadonlySet<string>,
): string[] => {
  if (statement.moduleSpecifier || !statement.exportClause || !ts.isNamedExports(statement.exportClause)) return [];
  return statement.exportClause.elements.flatMap((element) => {
    const localName = element.propertyName?.text ?? element.name.text;
    return localUngatedComponentNames.has(localName) ? [element.name.text] : [];
  });
};

const reExportedUngatedOwnerNames = (
  rootDir: string,
  filePath: string,
  statement: ts.ExportDeclaration,
  fileSet: ReadonlySet<string>,
  exportedQueryOwnerIndex: ReadonlyMap<string, ReadonlySet<string>>,
): string[] => {
  if (!statement.moduleSpecifier || !ts.isStringLiteral(statement.moduleSpecifier)) return [];
  const resolvedPath = resolveImportPath(rootDir, filePath, statement.moduleSpecifier.text, fileSet);
  if (resolvedPath === null) return [];
  const exportedOwners = exportedQueryOwnerIndex.get(resolvedPath);
  if (!exportedOwners) return [];

  if (!statement.exportClause) return [...exportedOwners];
  if (!ts.isNamedExports(statement.exportClause)) return [];
  return statement.exportClause.elements.flatMap((element) => {
    const importedName = element.propertyName?.text ?? element.name.text;
    return exportedOwners.has(importedName) ? [element.name.text] : [];
  });
};

const exportedUngatedOwnerNamesForStatement = (
  source: ts.SourceFile,
  statement: ts.Statement,
  localUngatedComponentNames: ReadonlySet<string>,
  queryHookNames: ReadonlySet<string>,
  hasUngatedQuery: UngatedQueryDetector,
): string[] => {
  if (ts.isFunctionDeclaration(statement)) {
    return exportedUngatedFunctionOwnerNames(
      source,
      statement,
      localUngatedComponentNames,
      queryHookNames,
      hasUngatedQuery,
    );
  }
  if (ts.isVariableStatement(statement)) {
    return exportedUngatedVariableOwnerNames(statement, localUngatedComponentNames);
  }
  if (ts.isExportAssignment(statement)) {
    if (ts.isIdentifier(statement.expression) && localUngatedComponentNames.has(statement.expression.text)) {
      return ["default"];
    }
    if (
      (ts.isArrowFunction(statement.expression) || ts.isFunctionExpression(statement.expression)) &&
      hasUngatedQuery(source, statement.expression, queryHookNames)
    ) {
      return ["default"];
    }
  }
  if (ts.isExportDeclaration(statement)) {
    return exportedUngatedNamedExportOwnerNames(statement, localUngatedComponentNames);
  }
  return [];
};

const collectExportedUngatedQueryOwnerComponents = (
  source: ts.SourceFile,
  localUngatedComponentNames: ReadonlySet<string>,
  queryHookNames: ReadonlySet<string>,
  hasUngatedQuery: UngatedQueryDetector,
): ReadonlySet<string> => {
  const names = new Set<string>();
  source.statements.forEach((statement) => {
    exportedUngatedOwnerNamesForStatement(
      source,
      statement,
      localUngatedComponentNames,
      queryHookNames,
      hasUngatedQuery,
    ).forEach((name) => {
      names.add(name);
    });
  });
  return names;
};

const sourceFileCandidates = (basePath: string): string[] => [
  basePath,
  `${basePath}.tsx`,
  `${basePath}.ts`,
  path.join(basePath, "index.tsx"),
  path.join(basePath, "index.ts"),
];

const resolveImportPath = (
  rootDir: string,
  importerPath: string,
  specifier: string,
  fileSet: ReadonlySet<string>,
): string | null => {
  const basePath = specifier.startsWith("@/")
    ? path.join(rootDir, "frontend", "src", specifier.slice(2))
    : specifier.startsWith(".")
      ? path.resolve(path.dirname(importerPath), specifier)
      : null;
  if (basePath === null) return null;

  for (const candidate of sourceFileCandidates(basePath)) {
    const normalized = normalizeFilePath(candidate);
    if (fileSet.has(normalized)) return normalized;
  }
  return null;
};

type LocalUngatedComponentCollector = (
  source: ts.SourceFile,
  queryHookNames: ReadonlySet<string>,
) => ReadonlySet<string>;

export const collectExportedQueryOwnerIndex = (
  rootDir: string,
  files: string[],
  queryHookNames: ReadonlySet<string>,
  shouldSkip: (filePath: string) => boolean,
  collectUngatedQueryOwnerComponents: LocalUngatedComponentCollector,
  hasUngatedQuery: UngatedQueryDetector,
): ReadonlyMap<string, ReadonlySet<string>> => {
  const index = new Map<string, ReadonlySet<string>>();
  const sourceByFile = new Map<string, ts.SourceFile>();
  for (const filePath of files) {
    if (shouldSkip(filePath) || (!filePath.endsWith(".ts") && !filePath.endsWith(".tsx"))) continue;
    const source = ts.createSourceFile(filePath, fs.readFileSync(filePath, "utf8"), ts.ScriptTarget.Latest, true);
    sourceByFile.set(normalizeFilePath(filePath), source);
    const localQueryHookNames = collectLocalQueryHookNames(source, queryHookNames);
    const localOwners = collectUngatedQueryOwnerComponents(source, localQueryHookNames);
    const exportedOwners = collectExportedUngatedQueryOwnerComponents(
      source,
      localOwners,
      localQueryHookNames,
      hasUngatedQuery,
    );
    if (exportedOwners.size > 0) index.set(normalizeFilePath(filePath), exportedOwners);
  }
  const fileSet = new Set(files.map((filePath) => normalizeFilePath(filePath)));
  for (const [filePath, source] of sourceByFile) {
    const owners = new Set(index.get(filePath) ?? []);
    source.statements.forEach((statement) => {
      if (!ts.isExportDeclaration(statement)) return;
      reExportedUngatedOwnerNames(rootDir, filePath, statement, fileSet, index).forEach((name) => {
        owners.add(name);
      });
    });
    if (owners.size > 0) index.set(filePath, owners);
  }
  return index;
};

export interface ImportedQueryOwnerComponents {
  readonly names: ReadonlySet<string>;
  readonly namespaces: ReadonlyMap<string, ReadonlySet<string>>;
}

const collectImportedQueryOwnerComponentsFromStatement = (
  rootDir: string,
  filePath: string,
  statement: ts.ImportDeclaration,
  fileSet: ReadonlySet<string>,
  exportedQueryOwnerIndex: ReadonlyMap<string, ReadonlySet<string>>,
  names: Set<string>,
  namespaces: Map<string, ReadonlySet<string>>,
): void => {
  if (!ts.isStringLiteral(statement.moduleSpecifier)) return;
  const resolvedPath = resolveImportPath(rootDir, filePath, statement.moduleSpecifier.text, fileSet);
  if (resolvedPath === null) return;
  const exportedOwners = exportedQueryOwnerIndex.get(resolvedPath);
  if (!exportedOwners) return;

  const importClause = statement.importClause;
  if (!importClause) return;
  if (importClause.name && exportedOwners.has("default")) names.add(importClause.name.text);

  const namedBindings = importClause.namedBindings;
  if (!namedBindings) return;
  if (ts.isNamespaceImport(namedBindings)) {
    namespaces.set(namedBindings.name.text, exportedOwners);
    return;
  }
  if (!ts.isNamedImports(namedBindings)) return;
  namedBindings.elements.forEach((element) => {
    const importedName = element.propertyName?.text ?? element.name.text;
    if (exportedOwners.has(importedName)) names.add(element.name.text);
  });
};

export const collectImportedQueryOwnerComponents = (
  rootDir: string,
  filePath: string,
  source: ts.SourceFile,
  fileSet: ReadonlySet<string>,
  exportedQueryOwnerIndex: ReadonlyMap<string, ReadonlySet<string>>,
): ImportedQueryOwnerComponents => {
  const names = new Set<string>();
  const namespaces = new Map<string, ReadonlySet<string>>();
  source.statements.forEach((statement) => {
    if (!ts.isImportDeclaration(statement)) return;
    collectImportedQueryOwnerComponentsFromStatement(
      rootDir,
      filePath,
      statement,
      fileSet,
      exportedQueryOwnerIndex,
      names,
      namespaces,
    );
  });
  return { names, namespaces };
};
