import { parse, type TSESTree } from "@typescript-eslint/typescript-estree";

export const parseSource = (content: string, filePath: string): TSESTree.Program =>
  parse(content, {
    loc: true,
    range: true,
    jsx: true,
    errorOnUnknownASTType: false,
    errorOnTypeScriptSyntacticAndSemanticIssues: false,
    filePath,
  });

const isTraversableNode = (item: unknown): item is TSESTree.Node =>
  item !== null && typeof item === "object" && "type" in item;

const getTraversableChildren = (node: TSESTree.Node): TSESTree.Node[] =>
  Object.entries(node).flatMap(([key, child]) => {
    if (key === "parent" || !child || typeof child !== "object") {
      return [];
    }
    if (Array.isArray(child)) {
      return child.filter(isTraversableNode);
    }
    return isTraversableNode(child) ? [child] : [];
  });

export const traverseWhile = (
  node: TSESTree.Node,
  visit: (node: TSESTree.Node) => boolean,
  seen = new WeakSet<object>(),
): void => {
  if (seen.has(node)) {
    return;
  }
  seen.add(node);
  if (!visit(node)) {
    return;
  }

  for (const child of getTraversableChildren(node)) {
    traverseWhile(child, visit, seen);
  }
};

export const traverse = (node: TSESTree.Node, visit: (node: TSESTree.Node) => void): void => {
  traverseWhile(node, (current) => {
    visit(current);
    return true;
  });
};

export const getJsxName = (name: TSESTree.JSXTagNameExpression): string | null => {
  if (name.type === "JSXIdentifier") {
    return name.name;
  }
  if (name.type === "JSXMemberExpression") {
    const objectName = getJsxName(name.object);
    return objectName ? `${objectName}.${name.property.name}` : null;
  }
  return null;
};

export const getJsxElementChildren = (node: TSESTree.JSXElement): TSESTree.JSXElement[] =>
  node.children.filter((child): child is TSESTree.JSXElement => child.type === "JSXElement");
