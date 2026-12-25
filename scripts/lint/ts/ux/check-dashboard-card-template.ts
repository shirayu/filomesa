import fs from "node:fs";
import path from "node:path";
import type { TSESTree } from "@typescript-eslint/typescript-estree";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { extractImportsFromAST } from "../architecture/frontend-architecture/ast-utils";
import { getJsxElementChildren, getJsxName, parseSource, traverse } from "./page-template-ast";
import { lineNumberOf, toRelativePath } from "./ui-template-lint-utils";

const DASHBOARD_FILES = ["frontend/src/pages/admin/root.tsx", "frontend/src/pages/settings/root.tsx"] as const;
// regex: justified - parses repository source for repository analysis or contract tooling
const SHORTCUT_LAYOUT_CLASS_PATTERN = /\b(?:rounded|border|bg-card|p[trblxy]?-\S+|hover:|group)\b/;
// regex: justified - parses repository source for repository analysis or contract tooling
const GRID_LAYOUT_CLASS_PATTERN = /\b(?:grid|gap-\S+|grid-cols-\S+)\b/;

const getStringValue = (node: TSESTree.Node | null | undefined): string[] => {
  if (!node) {
    return [];
  }
  if (node.type === "Literal" && typeof node.value === "string") {
    return [node.value];
  }
  if (node.type === "TemplateLiteral") {
    return node.quasis.map((item) => item.value.cooked ?? item.value.raw);
  }
  if (node.type === "JSXExpressionContainer") {
    return getStringValue(node.expression);
  }
  if (node.type === "CallExpression") {
    return node.arguments.flatMap((argument) => getStringValue(argument));
  }
  return [];
};

const getClassNameValues = (node: TSESTree.JSXElement): string[] => {
  for (const attribute of node.openingElement.attributes) {
    if (attribute.type === "JSXAttribute" && attribute.name.name === "className") {
      return getStringValue(attribute.value);
    }
  }
  return [];
};

const hasNamedImport = (ast: TSESTree.Program, importPath: string, name: string): boolean =>
  extractImportsFromAST(ast).some(
    (importInfo) => importInfo.importPath === importPath && importInfo.specifiers.named.includes(name),
  );

const collectDashboardIssues = (rootDir: string, relativeFile: string): Issue[] => {
  const filePath = path.join(rootDir, relativeFile);
  if (!fs.existsSync(filePath)) {
    return [];
  }

  const content = fs.readFileSync(filePath, "utf8");
  const ast = parseSource(content, filePath);
  const relativePath = toRelativePath(rootDir, filePath);
  const issues: Issue[] = [];
  const cardImportIndex = content.indexOf("@/components/ui/card");
  if (cardImportIndex >= 0) {
    issues.push({
      file: relativePath,
      line: lineNumberOf(content, cardImportIndex),
      message: "Dashboard shortcut cards must use DashboardShortcutCard/DashboardShortcutGrid.",
    });
  }

  // regex: justified - parses repository source for repository analysis or contract tooling
  const localShortcutIndex = content.search(/\b(?:const|function)\s+ShortcutCard\b/);
  if (localShortcutIndex >= 0) {
    issues.push({
      file: relativePath,
      line: lineNumberOf(content, localShortcutIndex),
      message: "Do not reimplement dashboard ShortcutCard locally; use components/layout/body.",
    });
  }

  const importsLink = hasNamedImport(ast, "react-router", "Link");
  traverse(ast, (node) => {
    if (node.type !== "JSXElement" || !importsLink || getJsxName(node.openingElement.name) !== "Link") {
      return;
    }
    if (!getClassNameValues(node).some((value) => SHORTCUT_LAYOUT_CLASS_PATTERN.test(value))) {
      return;
    }
    issues.push({
      file: relativePath,
      line: node.loc?.start.line,
      message: "Dashboard shortcut links must use DashboardShortcutCard/DashboardShortcutGrid.",
    });
  });

  traverse(ast, (node) => {
    if (node.type !== "JSXElement" || getJsxName(node.openingElement.name) !== "DashboardShortcutGrid") {
      return;
    }
    const children = getJsxElementChildren(node);
    if (children.length !== 1) {
      return;
    }
    const [onlyChild] = children;
    let reimplementsGrid = false;
    traverse(onlyChild, (descendant) => {
      if (descendant.type !== "JSXElement") {
        return;
      }
      if (getClassNameValues(descendant).some((value) => GRID_LAYOUT_CLASS_PATTERN.test(value))) {
        reimplementsGrid = true;
      }
    });
    if (!reimplementsGrid) {
      return;
    }
    issues.push({
      file: relativePath,
      line: node.loc?.start.line,
      message:
        "DashboardShortcutGrid must render DashboardShortcutCard directly; do not wrap a single child that " +
        "reimplements grid/gap layout. Use DashboardShortcutGroupList for grouped shortcuts.",
    });
  });

  return issues;
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] =>
  DASHBOARD_FILES.flatMap((relativeFile) => collectDashboardIssues(rootDir, relativeFile));

if (isCli(import.meta.url)) {
  void runCli(runCheck, "Dashboard shortcut cards use approved layout body components.");
}
