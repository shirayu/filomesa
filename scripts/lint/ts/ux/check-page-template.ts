import fs from "node:fs/promises";
import path from "node:path";
import type { TSESTree } from "@typescript-eslint/typescript-estree";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { extractImportsFromAST } from "../architecture/frontend-architecture/ast-utils";
import { getJsxName, parseSource, traverse, traverseWhile } from "./page-template-ast";
import { collectTemplateBodyIssues } from "./page-template-body";
import { buildPageTemplateContext, type PageTemplateContext } from "./page-template-owners";
import { listFilesAsync } from "./ui-template-lint-utils";

const DIRECT_PAGE_CONTAINER_IMPORT_PATH = "@/components/layout/PageContainer";
const PAGE_TEMPLATE_IMPORT_PATH = "@/components/layout/page-templates";
const NARROW_DETAIL_TEMPLATE_NAME = "DetailPageTemplate";
const WIDE_SETTINGS_PAGE_PREFIXES = ["frontend/src/pages/admin/", "frontend/src/pages/settings/"] as const;
const shouldCheckPageFile = (relativePath: string) =>
  relativePath.startsWith("frontend/src/pages/") &&
  relativePath.endsWith(".tsx") &&
  !relativePath.includes("__tests__") &&
  !relativePath.includes(".test.");

const isNavigateOrNullOnlyPage = (ast: TSESTree.Program): boolean => {
  let hasReturn = false;
  let hasBlockingReturn = false;

  traverse(ast, (node) => {
    if (node.type !== "ReturnStatement") {
      return;
    }

    hasReturn = true;
    const argument = node.argument;
    if (!argument) {
      return;
    }
    if (argument.type === "Literal" && argument.value === null) {
      return;
    }
    if (argument.type === "JSXElement" && getJsxName(argument.openingElement.name) === "Navigate") {
      return;
    }
    hasBlockingReturn = true;
  });
  return hasReturn && !hasBlockingReturn;
};

const hasImportedComponent = (ast: TSESTree.Program, componentName: string, importPath: string): boolean =>
  extractImportsFromAST(ast).some(
    (importInfo) => importInfo.importPath === importPath && importInfo.specifiers.named.includes(componentName),
  );

const isWideSettingsPage = (relativePath: string): boolean =>
  WIDE_SETTINGS_PAGE_PREFIXES.some((prefix) => relativePath.startsWith(prefix));

const hasJsxUsage = (ast: TSESTree.Program, componentName: string): boolean => {
  let found = false;
  traverse(ast, (node) => {
    if (node.type === "JSXElement" && getJsxName(node.openingElement.name) === componentName) {
      found = true;
    }
  });
  return found;
};

const getImportedPageTemplateOwnerNames = (ast: TSESTree.Program, context: PageTemplateContext): Set<string> =>
  new Set(
    context.owners.flatMap(({ componentName, importPath }) =>
      hasImportedComponent(ast, componentName, importPath) ? [componentName] : [],
    ),
  );

const isAllowedTemplateRoot = (ast: TSESTree.Program, context: PageTemplateContext, rootName: string): boolean =>
  context.ownerNames.has(rootName) && getImportedPageTemplateOwnerNames(ast, context).has(rootName);

const isNavigateElement = (node: TSESTree.Node | null | undefined): boolean =>
  node?.type === "JSXElement" && getJsxName(node.openingElement.name) === "Navigate";

const isNullLiteral = (node: TSESTree.Node | null | undefined): boolean =>
  node?.type === "Literal" && node.value === null;

const isNullOnlyReturnArgument = (argument: TSESTree.ReturnStatement["argument"]): boolean => {
  if (!argument) {
    return true;
  }
  if (isNullLiteral(argument) || isNavigateElement(argument)) {
    return true;
  }
  if (argument.type === "ConditionalExpression") {
    return isNullOnlyReturnArgument(argument.consequent) && isNullOnlyReturnArgument(argument.alternate);
  }
  return false;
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

const isRouteComponentNode = (node: TSESTree.Node): boolean =>
  node.type === "FunctionDeclaration" || node.type === "ArrowFunctionExpression" || node.type === "FunctionExpression";

const getExportedVariableComponents = (declaration: TSESTree.VariableDeclaration): TSESTree.Node[] =>
  declaration.declarations.flatMap((item) => (item.init && isRouteComponentNode(item.init) ? [item.init] : []));

const getNamedExportComponentNodes = (statement: TSESTree.ExportNamedDeclaration): TSESTree.Node[] => {
  const declaration = statement.declaration;
  if (!declaration) {
    return [];
  }
  if (declaration.type === "FunctionDeclaration") {
    return [declaration];
  }
  return declaration.type === "VariableDeclaration" ? getExportedVariableComponents(declaration) : [];
};

const getExportedRouteComponentNodes = (ast: TSESTree.Program): TSESTree.Node[] => {
  return ast.body.flatMap((statement) => {
    if (statement.type === "ExportDefaultDeclaration") {
      const declaration = statement.declaration;
      return isRouteComponentNode(declaration) ? [declaration] : [];
    }
    return statement.type === "ExportNamedDeclaration" ? getNamedExportComponentNodes(statement) : [];
  });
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

const getDirectPagePrimitiveIssues = (ast: TSESTree.Program, relativePath: string): Issue[] => {
  if (hasImportedComponent(ast, "PageContainer", DIRECT_PAGE_CONTAINER_IMPORT_PATH)) {
    return [
      {
        file: relativePath,
        message: "Page files must use one of the approved page templates instead of PageContainer directly.",
      },
    ];
  }

  return [];
};

const getScopedTemplateIssues = (ast: TSESTree.Program, relativePath: string): Issue[] => {
  if (!isWideSettingsPage(relativePath)) {
    return [];
  }

  if (!hasImportedComponent(ast, NARROW_DETAIL_TEMPLATE_NAME, PAGE_TEMPLATE_IMPORT_PATH)) {
    return [];
  }

  return [
    {
      file: relativePath,
      message:
        "Admin and Settings pages must not use DetailPageTemplate because it applies the narrow detail width. " +
        "Use DashboardPageTemplate, ListPageTemplate, SettingsFormPageTemplate, or a domain-specific wide template.",
    },
  ];
};

const getInvalidTemplateRootIssue = (relativePath: string, line?: number): Issue => ({
  file: relativePath,
  line,
  message: "Route page return root must be one of the approved page template components.",
});

const collectTemplateRootIssues = (
  ast: TSESTree.Program,
  context: PageTemplateContext,
  relativePath: string,
  root: TSESTree.JSXElement | null,
  line?: number,
): Issue[] => {
  const rootName = root ? getJsxName(root.openingElement.name) : null;
  if (!root || !rootName || !isAllowedTemplateRoot(ast, context, rootName)) {
    return [getInvalidTemplateRootIssue(relativePath, line ?? root?.loc?.start.line)];
  }

  const issues: Issue[] = [];
  collectTemplateBodyIssues(ast, root, relativePath, issues);
  return issues;
};

const getRouteComponentIssues = (
  ast: TSESTree.Program,
  context: PageTemplateContext,
  relativePath: string,
  component: TSESTree.Node,
): Issue[] => {
  const expressionRoot =
    component.type === "ArrowFunctionExpression" && component.expression ? getJsxRoot(component.body) : null;
  const expressionIssues = expressionRoot ? collectTemplateRootIssues(ast, context, relativePath, expressionRoot) : [];
  const returnIssues = collectReturnStatements(component).flatMap((returnStatement) =>
    isNullOnlyReturnArgument(returnStatement.argument)
      ? []
      : collectTemplateRootIssues(
          ast,
          context,
          relativePath,
          getJsxRoot(returnStatement.argument),
          returnStatement.loc?.start.line,
        ),
  );
  return [...expressionIssues, ...returnIssues];
};

const getMissingRouteComponentIssues = (
  ast: TSESTree.Program,
  context: PageTemplateContext,
  relativePath: string,
  routeComponents: TSESTree.Node[],
): Issue[] => {
  if (routeComponents.length > 0 || context.owners.some(({ componentName }) => hasJsxUsage(ast, componentName))) {
    return [];
  }
  return [
    {
      file: relativePath,
      message: "Route pages must use one of the approved page template components.",
    },
  ];
};

const checkPageFile = async (rootDir: string, context: PageTemplateContext, filePath: string): Promise<Issue[]> => {
  const relativePath = path.relative(rootDir, filePath).replaceAll(path.sep, "/");

  if (!shouldCheckPageFile(relativePath)) {
    return [];
  }

  const content = await fs.readFile(filePath, "utf8");
  const ast = parseSource(content, filePath);

  if (isNavigateOrNullOnlyPage(ast)) {
    return [];
  }

  const directPrimitiveIssues = getDirectPagePrimitiveIssues(ast, relativePath);
  if (directPrimitiveIssues.length > 0) {
    return directPrimitiveIssues;
  }

  const scopedTemplateIssues = getScopedTemplateIssues(ast, relativePath);
  if (scopedTemplateIssues.length > 0) {
    return scopedTemplateIssues;
  }

  const routeComponents = getExportedRouteComponentNodes(ast);
  const componentIssues = routeComponents.flatMap((component) =>
    getRouteComponentIssues(ast, context, relativePath, component),
  );
  return componentIssues.length > 0
    ? componentIssues
    : getMissingRouteComponentIssues(ast, context, relativePath, routeComponents);
};

export const runCheck = async (rootDir: string = process.cwd()): Promise<Issue[]> => {
  const files = await listFilesAsync(rootDir, "frontend/src");
  const context = await buildPageTemplateContext(rootDir, files);
  const pageIssues = await Promise.all(files.map((filePath) => checkPageFile(rootDir, context, filePath)));
  return pageIssues.flat();
};

if (isCli(import.meta.url)) {
  void runCli(runCheck, "All route pages use page templates.");
}
