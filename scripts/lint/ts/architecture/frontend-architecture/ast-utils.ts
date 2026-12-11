import type { TSESTree } from "@typescript-eslint/typescript-estree";

export type ImportSpecifiers = {
  named: string[];
  defaults: boolean;
  namespace: boolean;
  isReExportAll: boolean;
};

export type ImportInfo = { line: number; importPath: string; specifiers: ImportSpecifiers };

export type RawTanstackQueryHookUse = {
  hookName: "useInfiniteQuery" | "useMutation" | "useQuery" | "*";
  line: number;
};

export function stringLiteralValue(node: TSESTree.Literal): string | null {
  return typeof node.value === "string" ? node.value : null;
}

function createEmptySpecifiers(): ImportSpecifiers {
  return { named: [], defaults: false, namespace: false, isReExportAll: false };
}

export function identifierOrStringLiteralName(node: TSESTree.Identifier | TSESTree.StringLiteral): string {
  return node.type === "Identifier" ? node.name : node.value;
}

function importFromImportDeclaration(node: TSESTree.ImportDeclaration): ImportInfo | null {
  const importPath = stringLiteralValue(node.source);
  if (importPath === null) {
    return null;
  }
  const specifiers = createEmptySpecifiers();
  for (const spec of node.specifiers) {
    if (spec.type === "ImportDefaultSpecifier") {
      specifiers.defaults = true;
    } else if (spec.type === "ImportNamespaceSpecifier") {
      specifiers.namespace = true;
    } else if (spec.type === "ImportSpecifier") {
      specifiers.named.push(identifierOrStringLiteralName(spec.imported));
    }
  }
  return {
    line: node.loc!.start.line,
    importPath,
    specifiers,
  };
}

function importFromExportNamedDeclaration(node: TSESTree.ExportNamedDeclaration): ImportInfo | null {
  if (!node.source) {
    return null;
  }
  const importPath = stringLiteralValue(node.source);
  if (importPath === null) {
    return null;
  }
  const specifiers = createEmptySpecifiers();
  for (const spec of node.specifiers) {
    if (spec.type === "ExportSpecifier") {
      specifiers.named.push(identifierOrStringLiteralName(spec.local));
    }
  }
  return {
    line: node.loc!.start.line,
    importPath,
    specifiers,
  };
}

function importFromExportAllDeclaration(node: TSESTree.ExportAllDeclaration): ImportInfo | null {
  const importPath = stringLiteralValue(node.source);
  if (importPath === null) {
    return null;
  }
  return {
    line: node.loc!.start.line,
    importPath,
    specifiers: { ...createEmptySpecifiers(), isReExportAll: true },
  };
}

function importFromImportExpression(node: TSESTree.ImportExpression): ImportInfo | null {
  if (node.source.type !== "Literal" || typeof node.source.value !== "string") {
    return null;
  }
  return {
    line: node.loc!.start.line,
    importPath: node.source.value,
    specifiers: createEmptySpecifiers(),
  };
}

function extractImportFromNode(node: TSESTree.Node): ImportInfo | null {
  if (node.type === "ImportDeclaration") {
    return importFromImportDeclaration(node);
  }
  if (node.type === "ExportNamedDeclaration") {
    return importFromExportNamedDeclaration(node);
  }
  if (node.type === "ExportAllDeclaration") {
    return importFromExportAllDeclaration(node);
  }
  if (node.type === "ImportExpression") {
    return importFromImportExpression(node);
  }
  return null;
}

function isTraversableNode(item: unknown): item is TSESTree.Node {
  return item !== null && typeof item === "object" && "type" in item;
}

function traverseArrayChildren(children: unknown[], traverse: (node: TSESTree.Node) => void): void {
  for (const item of children) {
    if (isTraversableNode(item)) {
      traverse(item);
    }
  }
}

function traverseChildren(node: TSESTree.Node, traverse: (node: TSESTree.Node) => void): void {
  for (const child of Object.values(node)) {
    if (Array.isArray(child)) {
      traverseArrayChildren(child, traverse);
    } else if (isTraversableNode(child)) {
      traverse(child);
    }
  }
}

export function extractImportsFromAST(ast: TSESTree.Program): ImportInfo[] {
  const imports: ImportInfo[] = [];

  const traverse = (node: TSESTree.Node): void => {
    const importInfo = extractImportFromNode(node);
    if (importInfo) {
      imports.push(importInfo);
    }

    traverseChildren(node, traverse);
  };

  traverse(ast);
  return imports;
}

function rawHookName(value: string): RawTanstackQueryHookUse["hookName"] | null {
  switch (value) {
    case "useInfiniteQuery":
    case "useMutation":
    case "useQuery":
      return value;
    default:
      return null;
  }
}

function memberPropertyName(node: TSESTree.MemberExpression): string | null {
  if (!node.computed && node.property.type === "Identifier") {
    return node.property.name;
  }
  if (node.computed && node.property.type === "Literal" && typeof node.property.value === "string") {
    return node.property.value;
  }
  return null;
}

function isTanstackReactQuerySource(source: TSESTree.Literal | null | undefined): boolean {
  return source !== null && source !== undefined && stringLiteralValue(source) === "@tanstack/react-query";
}

function collectRawImportUses(
  node: TSESTree.ImportDeclaration,
  namespaceImports: Set<string>,
): RawTanstackQueryHookUse[] {
  const uses: RawTanstackQueryHookUse[] = [];
  for (const specifier of node.specifiers) {
    if (specifier.type === "ImportNamespaceSpecifier") {
      namespaceImports.add(specifier.local.name);
      continue;
    }
    if (specifier.type !== "ImportSpecifier") {
      continue;
    }
    const hookName = rawHookName(identifierOrStringLiteralName(specifier.imported));
    if (hookName) {
      uses.push({ hookName, line: specifier.loc?.start.line ?? node.loc?.start.line ?? 1 });
    }
  }
  return uses;
}

function collectRawReExportUses(node: TSESTree.ExportNamedDeclaration): RawTanstackQueryHookUse[] {
  const uses: RawTanstackQueryHookUse[] = [];
  for (const specifier of node.specifiers) {
    if (specifier.type !== "ExportSpecifier") {
      continue;
    }
    const hookName = rawHookName(identifierOrStringLiteralName(specifier.local));
    if (hookName) {
      uses.push({ hookName, line: specifier.loc?.start.line ?? node.loc?.start.line ?? 1 });
    }
  }
  return uses;
}

function collectTopLevelRawUses(
  node: TSESTree.ProgramStatement,
  namespaceImports: Set<string>,
): RawTanstackQueryHookUse[] {
  if (node.type === "ImportDeclaration" && isTanstackReactQuerySource(node.source)) {
    return collectRawImportUses(node, namespaceImports);
  }
  if (node.type === "ExportNamedDeclaration" && isTanstackReactQuerySource(node.source)) {
    return collectRawReExportUses(node);
  }
  if (node.type === "ExportAllDeclaration" && isTanstackReactQuerySource(node.source)) {
    return [{ hookName: "*", line: node.loc?.start.line ?? 1 }];
  }
  return [];
}

function rawNamespaceMemberUse(node: TSESTree.Node, namespaceImports: Set<string>): RawTanstackQueryHookUse | null {
  if (node.type !== "MemberExpression" || node.object.type !== "Identifier") {
    return null;
  }
  if (!namespaceImports.has(node.object.name)) {
    return null;
  }
  const propertyName = memberPropertyName(node);
  const hookName = propertyName ? rawHookName(propertyName) : null;
  return hookName ? { hookName, line: node.loc?.start.line ?? 1 } : null;
}

function rawNamespaceDestructureUses(node: TSESTree.Node, namespaceImports: Set<string>): RawTanstackQueryHookUse[] {
  if (
    node.type !== "VariableDeclarator" ||
    node.id.type !== "ObjectPattern" ||
    node.init?.type !== "Identifier" ||
    !namespaceImports.has(node.init.name)
  ) {
    return [];
  }
  const uses: RawTanstackQueryHookUse[] = [];
  for (const property of node.id.properties) {
    if (property.type !== "Property" || property.key.type !== "Identifier") {
      continue;
    }
    const hookName = rawHookName(property.key.name);
    if (hookName) {
      uses.push({ hookName, line: property.loc?.start.line ?? node.loc?.start.line ?? 1 });
    }
  }
  return uses;
}

function collectRawNamespaceUses(ast: TSESTree.Program, namespaceImports: Set<string>): RawTanstackQueryHookUse[] {
  const uses: RawTanstackQueryHookUse[] = [];
  const traverse = (node: TSESTree.Node): void => {
    const memberUse = rawNamespaceMemberUse(node, namespaceImports);
    if (memberUse) {
      uses.push(memberUse);
    }
    uses.push(...rawNamespaceDestructureUses(node, namespaceImports));
    traverseChildren(node, traverse);
  };
  traverse(ast);
  return uses;
}

export function extractRawTanstackQueryHookUses(ast: TSESTree.Program): RawTanstackQueryHookUse[] {
  const namespaceImports = new Set<string>();
  const uses: RawTanstackQueryHookUse[] = [];
  for (const node of ast.body) {
    uses.push(...collectTopLevelRawUses(node, namespaceImports));
  }
  if (namespaceImports.size > 0) {
    uses.push(...collectRawNamespaceUses(ast, namespaceImports));
  }
  return uses;
}
