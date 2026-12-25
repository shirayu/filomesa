import fs from "node:fs";
import type { TSESTree } from "@typescript-eslint/typescript-estree";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { getJsxName, parseSource, traverse } from "./page-template-ast";
import { lineNumberOf, listFiles, toRelativePath } from "./ui-template-lint-utils";

const TARGET_ROOTS = [
  "frontend/src/pages",
  "frontend/src/features/admin-media",
  "frontend/src/features/media",
] as const;

// regex: justified - parses repository source for repository analysis or contract tooling
const RED_TEXT_CLASS_PATTERN = /\btext-red-(?:500|600)\b/g;
// regex: justified - parses repository source for repository analysis or contract tooling
const FULL_HEIGHT_CLASS_PATTERN = /^(?:h|min-h)-(?:64|\[calc\(100vh-4rem\)\])$/;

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
  if (node.type === "ArrayExpression") {
    return node.elements.flatMap((element) => getStringValues(element));
  }
  return [];
};

const getClassNameValues = (node: TSESTree.JSXElement): string[] => {
  for (const attribute of node.openingElement.attributes) {
    if (attribute.type === "JSXAttribute" && attribute.name.name === "className") {
      return getStringValues(attribute.value);
    }
  }
  return [];
};

const hasRawCenteredPageStateClasses = (className: string): boolean => {
  // regex: justified - parses repository source for repository analysis or contract tooling
  const tokens = className.split(/\s+/).filter(Boolean);
  return (
    tokens.includes("flex") &&
    tokens.includes("items-center") &&
    tokens.includes("justify-center") &&
    tokens.some((token) => FULL_HEIGHT_CLASS_PATTERN.test(token))
  );
};

const hasColSpanAttribute = (node: TSESTree.JSXElement): boolean =>
  node.openingElement.attributes.some(
    (attribute) => attribute.type === "JSXAttribute" && attribute.name.name === "colSpan",
  );

const hasRawTableStateRowClasses = (className: string): boolean => {
  // regex: justified - parses repository source for repository analysis or contract tooling
  const tokens = className.split(/\s+/).filter(Boolean);
  // regex: justified - parses repository source for repository analysis or contract tooling
  return tokens.includes("text-center") && tokens.some((token) => /^py-\d+$/.test(token));
};

const collectPageStateIssues = (rootDir: string, filePath: string): Issue[] => {
  const content = fs.readFileSync(filePath, "utf8");
  const ast = parseSource(content, filePath);
  const relativePath = toRelativePath(rootDir, filePath);
  const issues: Issue[] = [];

  for (const match of content.matchAll(RED_TEXT_CLASS_PATTERN)) {
    issues.push({
      file: relativePath,
      line: lineNumberOf(content, match.index),
      message: "Use text-destructive or PageState instead of raw red text utility classes.",
    });
  }

  traverse(ast, (node) => {
    if (node.type !== "JSXElement") {
      return;
    }

    if (hasRawCenteredPageStateClasses(getClassNameValues(node).join(" "))) {
      issues.push({
        file: relativePath,
        line: node.loc?.start.line,
        message: "Use PageState for page-level loading/error/empty placement.",
      });
      return;
    }

    if (getJsxName(node.openingElement.name) === "TableCell" && hasColSpanAttribute(node)) {
      if (hasRawTableStateRowClasses(getClassNameValues(node).join(" "))) {
        issues.push({
          file: relativePath,
          line: node.loc?.start.line,
          message: "Use TableStateRow for table loading/error/empty rows instead of a raw colSpan TableCell.",
        });
      }
    }
  });

  return issues;
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] =>
  listFiles(rootDir, TARGET_ROOTS).flatMap((filePath) => collectPageStateIssues(rootDir, filePath));

if (isCli(import.meta.url)) {
  void runCli(runCheck, "Page states use approved layout body components.");
}
