import fs from "node:fs";
import type { TSESTree } from "@typescript-eslint/typescript-estree";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { parseSource, traverse } from "./page-template-ast";
import { lineNumberOf, listFiles, toRelativePath } from "./ui-template-lint-utils";

const TARGET_ROOTS = ["frontend/src/pages/admin", "frontend/src/pages/settings"] as const;

const FORBIDDEN_CLASS_PATTERNS = [
  // regex: justified - parses repository source for repository analysis or contract tooling
  /\bcontainer\b/,
  // regex: justified - parses repository source for repository analysis or contract tooling
  /\bmax-w-(?:[a-z0-9]+|\[[^\]]+\])(?=\s|$)/,
  // regex: justified - parses repository source for repository analysis or contract tooling
  /\b(?:p|px|py)-[56]\b/,
  // regex: justified - parses repository source for repository analysis or contract tooling
  /\bspace-y-[56]\b/,
  // regex: justified - parses repository source for repository analysis or contract tooling
  /\bshadow-(?:sm|md|lg|xl|2xl)\b/,
] as const;

const ALLOWED_LAYOUT_COMPONENTS = new Set(["PageSection", "PageTemplateSection", "SettingsGroup", "TabsContent"]);

const hasExemption = (content: string, index: number): boolean => {
  const lineStart = content.lastIndexOf("\n", index) + 1;
  const lineEnd = content.indexOf("\n", index);
  const line = content.slice(lineStart, lineEnd === -1 ? undefined : lineEnd);
  return line.includes("lint: page-layout-exempt -");
};

const getRangeStart = (node: TSESTree.Node): number => node.range?.[0] ?? 0;

const getAttributeName = (attribute: TSESTree.JSXAttribute): string | null => {
  return attribute.name.type === "JSXIdentifier" ? attribute.name.name : null;
};

const getStringValues = (node: TSESTree.Node | null | undefined): string[] => {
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
    return getStringValues(node.expression);
  }
  if (node.type === "CallExpression") {
    return node.arguments.flatMap((argument) => getStringValues(argument));
  }
  if (node.type === "ConditionalExpression") {
    return [...getStringValues(node.consequent), ...getStringValues(node.alternate)];
  }
  return [];
};

const getJsxTagName = (node: TSESTree.JSXElement): string | null => {
  const name = node.openingElement.name;
  return name.type === "JSXIdentifier" ? name.name : null;
};

const isLayoutOwnerAttribute = (node: TSESTree.JSXElement, attributeName: string): boolean => {
  const tagName = getJsxTagName(node);
  if (attributeName === "contentClassName") {
    return tagName === "PageSection";
  }
  return attributeName === "className" && Boolean(tagName && ALLOWED_LAYOUT_COMPONENTS.has(tagName));
};

const findForbiddenClass = (value: string): string | null => {
  for (const pattern of FORBIDDEN_CLASS_PATTERNS) {
    const match = value.match(pattern);
    if (match?.[0]) {
      return match[0];
    }
  }
  return null;
};

const getAttributeIssue = (
  content: string,
  rootDir: string,
  filePath: string,
  node: TSESTree.JSXElement,
  attribute: TSESTree.JSXAttribute,
): Issue | null => {
  const attributeName = getAttributeName(attribute);
  if (attributeName !== "className" && attributeName !== "contentClassName") {
    return null;
  }
  if (isLayoutOwnerAttribute(node, attributeName)) {
    return null;
  }

  const index = getRangeStart(attribute);
  if (hasExemption(content, index)) {
    return null;
  }

  for (const value of getStringValues(attribute.value)) {
    const forbidden = findForbiddenClass(value);
    if (!forbidden) {
      continue;
    }
    return {
      file: toRelativePath(rootDir, filePath),
      line: attribute.loc?.start.line ?? lineNumberOf(content, index),
      message:
        `Page files must not set layout class "${forbidden}" directly. ` +
        "Use page templates and components/layout/body primitives instead.",
    };
  }

  return null;
};

const collectElementIssues = (content: string, rootDir: string, filePath: string, node: TSESTree.JSXElement): Issue[] =>
  node.openingElement.attributes.flatMap((attribute) => {
    if (attribute.type !== "JSXAttribute") {
      return [];
    }
    const issue = getAttributeIssue(content, rootDir, filePath, node, attribute);
    return issue ? [issue] : [];
  });

const collectFileIssues = (rootDir: string, filePath: string): Issue[] => {
  const content = fs.readFileSync(filePath, "utf8");
  const ast = parseSource(content, filePath);
  const issues: Issue[] = [];

  traverse(ast, (node) => {
    if (node.type !== "JSXElement") {
      return;
    }

    issues.push(...collectElementIssues(content, rootDir, filePath, node));
  });

  return issues;
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] => {
  const targetFiles = listFiles(rootDir, TARGET_ROOTS);
  return targetFiles.flatMap((filePath) => collectFileIssues(rootDir, filePath));
};

if (isCli(import.meta.url)) {
  void runCli(runCheck, "Admin and Settings pages keep layout classes behind shared layout primitives.");
}
