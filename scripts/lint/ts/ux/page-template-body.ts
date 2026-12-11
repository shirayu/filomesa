import type { TSESTree } from "@typescript-eslint/typescript-estree";
import type { Issue } from "../../../lib/lint-runner";
import { extractImportsFromAST } from "../architecture/frontend-architecture/ast-utils";
import { getJsxName, traverseWhile } from "./page-template-ast";

const DISALLOWED_BODY_COMPONENTS = new Set(["Card", "CardContent", "CardHeader", "CardTitle", "CardDescription"]);
const DISALLOWED_LAYOUT_CLASS_PATTERN =
  // regex: justified - parses repository source for repository analysis or contract tooling
  /(?:^|\s)(container|max-w-[^\s]+|p[trblxy]?-[^\s]+|space-[xy]-[^\s]+|grid|flex|rounded(?:-[^\s]+)?|border(?:-[^\s]+)?)(?:\s|$)/;

const PAGE_BODY_IMPORT_PATH_PREFIX = "@/components/layout/body";

const getStringAttributeValue = (attribute: TSESTree.JSXAttribute): string | null => {
  const value = attribute.value;
  if (!value) {
    return "";
  }
  if (value.type === "Literal" && typeof value.value === "string") {
    return value.value;
  }
  return null;
};

const getClassName = (node: TSESTree.JSXElement): string | null => {
  for (const attribute of node.openingElement.attributes) {
    if (attribute.type === "JSXAttribute" && attribute.name.name === "className") {
      return getStringAttributeValue(attribute);
    }
  }
  return null;
};

const isImportedBodyComponent = (ast: TSESTree.Program, componentName: string): boolean =>
  extractImportsFromAST(ast).some(
    (importInfo) =>
      (importInfo.importPath === PAGE_BODY_IMPORT_PATH_PREFIX ||
        importInfo.importPath.startsWith(`${PAGE_BODY_IMPORT_PATH_PREFIX}/`)) &&
      importInfo.specifiers.named.includes(componentName),
  );

const getTemplateBodyIssue = (node: TSESTree.JSXElement, relativePath: string): Issue | null => {
  const name = getJsxName(node.openingElement.name);
  if (!name) {
    return null;
  }

  if (DISALLOWED_BODY_COMPONENTS.has(name)) {
    return {
      file: relativePath,
      line: node.loc?.start.line,
      message: `${name} must be wrapped by an approved page-template body component or moved behind a feature owner component.`,
    };
  }

  // regex: justified - parses repository source for repository analysis or contract tooling
  if (!/^[a-z]/.test(name)) {
    return null;
  }

  const className = getClassName(node);
  return className && DISALLOWED_LAYOUT_CLASS_PATTERN.test(className)
    ? {
        file: relativePath,
        line: node.loc?.start.line,
        message: `Raw layout class "${className}" is not allowed inside page template children.`,
      }
    : null;
};

export const collectTemplateBodyIssues = (
  ast: TSESTree.Program,
  root: TSESTree.JSXElement,
  relativePath: string,
  issues: Issue[],
): void => {
  const visitDescendantElements = (node: TSESTree.Node): void => {
    traverseWhile(node, (current) => {
      if (current.type !== "JSXElement") {
        return true;
      }
      visitChild(current);
      return false;
    });
  };
  const visitChild = (node: TSESTree.JSXElement): void => {
    const name = getJsxName(node.openingElement.name);
    if (name && isImportedBodyComponent(ast, name)) {
      return;
    }
    const issue = getTemplateBodyIssue(node, relativePath);
    if (issue) {
      issues.push(issue);
      return;
    }
    node.children.forEach(visitDescendantElements);
  };
  root.children.forEach(visitDescendantElements);
};
