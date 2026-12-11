import fs from "node:fs/promises";
import path from "node:path";
import type { TSESTree } from "@typescript-eslint/typescript-estree";
import { getJsxElementChildren, getJsxName, parseSource, traverseWhile } from "./page-template-ast";

export type TemplateOwner = {
  componentName: string;
  importPath: string;
};

export type PageTemplateContext = {
  owners: readonly TemplateOwner[];
  ownerNames: ReadonlySet<string>;
};

const PAGE_TEMPLATE_SOURCE_RELATIVE_PATH = "frontend/src/components/layout/page-templates.tsx";
const PAGE_TEMPLATE_IMPORT_PATH = "@/components/layout/page-templates";

// regex: justified - parses repository source for repository analysis or contract tooling
const stripTsxExtension = (relativePath: string): string => relativePath.replace(/\.(?:tsx|ts)$/, "");

const toImportPath = (relativePath: string): string | null => {
  const normalized = relativePath.replaceAll(path.sep, "/");
  const prefix = "frontend/src/";
  return normalized.startsWith(prefix) ? `@/${stripTsxExtension(normalized.slice(prefix.length))}` : null;
};

const isPageTemplateComponentName = (name: string): boolean => name.endsWith("PageTemplate");

const isComponentNode = (node: TSESTree.Node): boolean =>
  node.type === "FunctionDeclaration" || node.type === "ArrowFunctionExpression" || node.type === "FunctionExpression";

const getFunctionName = (node: TSESTree.Node): string | null =>
  node.type === "FunctionDeclaration" && node.id?.type === "Identifier" ? node.id.name : null;

const getVariableComponentName = (declarator: TSESTree.VariableDeclarator): string | null =>
  declarator.id.type === "Identifier" && declarator.init && isComponentNode(declarator.init)
    ? declarator.id.name
    : null;

const addVariableComponents = (components: Map<string, TSESTree.Node>, declaration: TSESTree.VariableDeclaration) => {
  for (const declarator of declaration.declarations) {
    const name = getVariableComponentName(declarator);
    if (name && declarator.init) {
      components.set(name, declarator.init);
    }
  }
};

const addFunctionComponent = (components: Map<string, TSESTree.Node>, declaration: TSESTree.FunctionDeclaration) => {
  const name = getFunctionName(declaration);
  if (name) {
    components.set(name, declaration);
  }
};

const addDeclaredComponentsFromExport = (
  components: Map<string, TSESTree.Node>,
  statement: TSESTree.ExportNamedDeclaration,
) => {
  const declaration = statement.declaration;
  if (declaration?.type === "FunctionDeclaration") {
    addFunctionComponent(components, declaration);
  }
  if (declaration?.type === "VariableDeclaration") {
    addVariableComponents(components, declaration);
  }
};

const getDeclaredComponentNodes = (ast: TSESTree.Program): Map<string, TSESTree.Node> => {
  const components = new Map<string, TSESTree.Node>();

  for (const statement of ast.body) {
    if (statement.type === "FunctionDeclaration") {
      addFunctionComponent(components, statement);
    } else if (statement.type === "VariableDeclaration") {
      addVariableComponents(components, statement);
    } else if (statement.type === "ExportNamedDeclaration") {
      addDeclaredComponentsFromExport(components, statement);
    }
  }

  return components;
};

const addExportedVariableComponentNames = (names: Set<string>, declaration: TSESTree.VariableDeclaration) => {
  for (const declarator of declaration.declarations) {
    const name = getVariableComponentName(declarator);
    if (name) {
      names.add(name);
    }
  }
};

const addExportSpecifierNames = (names: Set<string>, specifiers: TSESTree.ExportNamedDeclaration["specifiers"]) => {
  for (const specifier of specifiers) {
    if (specifier.type === "ExportSpecifier" && specifier.exported.type === "Identifier") {
      names.add(specifier.exported.name);
    }
  }
};

const getExportedComponentNames = (ast: TSESTree.Program): Set<string> => {
  const names = new Set<string>();

  for (const statement of ast.body) {
    if (statement.type !== "ExportNamedDeclaration") {
      continue;
    }

    const declaration = statement.declaration;
    if (declaration?.type === "FunctionDeclaration") {
      const name = getFunctionName(declaration);
      if (name) {
        names.add(name);
      }
    } else if (declaration?.type === "VariableDeclaration") {
      addExportedVariableComponentNames(names, declaration);
    } else {
      addExportSpecifierNames(names, statement.specifiers);
    }
  }

  return names;
};

const collectReturnStatements = (node: TSESTree.Node): TSESTree.ReturnStatement[] => {
  const returns: TSESTree.ReturnStatement[] = [];

  traverseWhile(node, (current) => {
    // regex: justified - parses repository source for repository analysis or contract tooling
    if (current !== node && /Function/.test(current.type)) {
      return false;
    }
    if (current.type === "ArrowFunctionExpression" && current.expression) {
      return false;
    }
    if (current.type === "ReturnStatement") {
      returns.push(current);
      return false;
    }
    return true;
  });

  return returns;
};

const getJsxRoot = (node: TSESTree.Node | null | undefined): TSESTree.JSXElement | null => {
  if (!node) {
    return null;
  }
  if (node.type === "JSXElement") {
    return node;
  }
  if (node.type === "ConditionalExpression") {
    return getJsxRoot(node.consequent) ?? getJsxRoot(node.alternate);
  }
  return null;
};

const getComponentRoots = (component: TSESTree.Node): TSESTree.JSXElement[] => {
  if (component.type === "ArrowFunctionExpression" && component.expression) {
    const root = getJsxRoot(component.body);
    return root ? [root] : [];
  }

  return collectReturnStatements(component)
    .map((returnStatement) => getJsxRoot(returnStatement.argument))
    .filter((root): root is TSESTree.JSXElement => root !== null);
};

const rootDelegatesToTemplate = (
  root: TSESTree.JSXElement,
  approvedTemplateNames: ReadonlySet<string>,
  localComponents: ReadonlyMap<string, TSESTree.Node>,
  seen: Set<string>,
): boolean => {
  const rootName = getJsxName(root.openingElement.name);
  if (!rootName) {
    return false;
  }
  if (approvedTemplateNames.has(rootName)) {
    return true;
  }
  if (localComponents.has(rootName) && !seen.has(rootName)) {
    seen.add(rootName);
    const component = localComponents.get(rootName);
    return component ? componentDelegatesToTemplate(component, approvedTemplateNames, localComponents, seen) : false;
  }
  // regex: justified - parses repository source for repository analysis or contract tooling
  if (/^[A-Z]/.test(rootName) && root.openingElement.attributes.length === 0) {
    const children = getJsxElementChildren(root);
    return children.length === 1 && rootDelegatesToTemplate(children[0], approvedTemplateNames, localComponents, seen);
  }
  return false;
};

const componentDelegatesToTemplate = (
  component: TSESTree.Node,
  approvedTemplateNames: ReadonlySet<string>,
  localComponents: ReadonlyMap<string, TSESTree.Node>,
  seen = new Set<string>(),
): boolean =>
  getComponentRoots(component).some((root) =>
    rootDelegatesToTemplate(root, approvedTemplateNames, localComponents, seen),
  );

const collectPageTemplateSourceOwners = async (rootDir: string): Promise<TemplateOwner[]> => {
  const sourcePath = path.join(rootDir, PAGE_TEMPLATE_SOURCE_RELATIVE_PATH);
  const content = await fs.readFile(sourcePath, "utf8");
  const ast = parseSource(content, sourcePath);

  return [...getExportedComponentNames(ast)]
    .filter(isPageTemplateComponentName)
    .map((componentName) => ({ componentName, importPath: PAGE_TEMPLATE_IMPORT_PATH }));
};

const collectDelegatingTemplateOwners = async (
  rootDir: string,
  files: readonly string[],
  approvedTemplateNames: ReadonlySet<string>,
): Promise<TemplateOwner[]> => {
  const owners: TemplateOwner[] = [];

  for (const filePath of files) {
    const relativePath = path.relative(rootDir, filePath).replaceAll(path.sep, "/");
    if (relativePath === PAGE_TEMPLATE_SOURCE_RELATIVE_PATH || !relativePath.endsWith(".tsx")) {
      continue;
    }

    const importPath = toImportPath(relativePath);
    if (!importPath) {
      continue;
    }

    const content = await fs.readFile(filePath, "utf8");
    const ast = parseSource(content, filePath);
    const localComponents = getDeclaredComponentNodes(ast);
    const exportedNames = [...getExportedComponentNames(ast)].filter(isPageTemplateComponentName);

    for (const componentName of exportedNames) {
      const component = localComponents.get(componentName);
      if (component && componentDelegatesToTemplate(component, approvedTemplateNames, localComponents)) {
        owners.push({ componentName, importPath });
      }
    }
  }

  return owners;
};

export const buildPageTemplateContext = async (
  rootDir: string,
  files: readonly string[],
): Promise<PageTemplateContext> => {
  const sourceOwners = await collectPageTemplateSourceOwners(rootDir);
  const sourceOwnerNames = new Set(sourceOwners.map((owner) => owner.componentName));
  const delegatingOwners = await collectDelegatingTemplateOwners(rootDir, files, sourceOwnerNames);
  const owners = [...sourceOwners, ...delegatingOwners];
  return {
    owners,
    ownerNames: new Set(owners.map((owner) => owner.componentName)),
  };
};
