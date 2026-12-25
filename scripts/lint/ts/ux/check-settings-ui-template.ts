import fs from "node:fs";
import path from "node:path";
import type { TSESTree } from "@typescript-eslint/typescript-estree";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { getJsxName, parseSource, traverse, traverseWhile } from "./page-template-ast";
import { lineNumberOf, listFiles, toRelativePath } from "./ui-template-lint-utils";

const TARGET_ROOTS = ["frontend/src/features/settings", "frontend/src/pages/settings"] as const;

const ADMIN_SETTINGS_FILES = [
  "frontend/src/pages/admin/chat-streaming-settings.tsx",
  "frontend/src/pages/admin/info.tsx",
  "frontend/src/pages/admin/logging.tsx",
  "frontend/src/pages/admin/media/settings.tsx",
  "frontend/src/pages/admin/model-selector.tsx",
] as const;

const FORBIDDEN_COMPONENTS = new Set([
  "Card",
  "CardHeader",
  "CardTitle",
  "CardDescription",
  "CardContent",
  "CardFooter",
]);
const SETTINGS_FIELD_COMPONENTS = new Set(["SettingsFormRow"]);
const SETTINGS_GROUP_COMPONENTS = new Set(["SettingsGroup"]);
const DIRTY_REQUIRED_COMPONENTS = new Set(["SettingsFormRow"]);
// regex: justified - parses repository source for repository analysis or contract tooling
const SETTINGS_CARD_FILE_PATTERN = /(?:^|[\\/])features[\\/]settings[\\/].*Card\.tsx$/;
// regex: justified - parses repository source for repository analysis or contract tooling
const SETTINGS_GROUP_CLASS_PATTERN = /\brounded-lg\b/;
const EDITABLE_ADMIN_SETTINGS_FILES = new Set([
  "frontend/src/pages/admin/chat-streaming-settings.tsx",
  "frontend/src/pages/admin/logging.tsx",
  "frontend/src/pages/admin/media/settings.tsx",
  "frontend/src/pages/admin/model-selector.tsx",
]);
// regex: justified - parses repository source for repository analysis or contract tooling
const ADMIN_EDIT_DIALOG_PATTERN = /^Edit.*Dialog$/;
// regex: justified - parses repository source for repository analysis or contract tooling
const ADMIN_SUMMARY_CARD_PATTERN = /SummaryCard$/;

const hasExemption = (content: string, index: number): boolean => {
  const lineStart = content.lastIndexOf("\n", index) + 1;
  const lineEnd = content.indexOf("\n", index);
  const line = content.slice(lineStart, lineEnd === -1 ? undefined : lineEnd);
  return line.includes("lint: settings-ui-exempt -");
};

const getRangeStart = (node: TSESTree.Node): number => node.range?.[0] ?? 0;

const createIssue = (
  rootDir: string,
  filePath: string,
  content: string,
  node: TSESTree.Node,
  message: string,
): Issue => {
  const index = getRangeStart(node);
  return {
    file: toRelativePath(rootDir, filePath),
    line: node.loc?.start.line ?? lineNumberOf(content, index),
    message,
  };
};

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

const hasJsxAttribute = (node: TSESTree.JSXElement, attributeName: string): boolean =>
  node.openingElement.attributes.some(
    (attribute) => attribute.type === "JSXAttribute" && attribute.name.name === attributeName,
  );

const getClassName = (node: TSESTree.JSXElement): string | null => {
  for (const attribute of node.openingElement.attributes) {
    if (attribute.type === "JSXAttribute" && attribute.name.name === "className") {
      return getStringAttributeValue(attribute);
    }
  }
  return null;
};

const isRawSectionReimplementingSettingsGroup = (node: TSESTree.JSXElement): boolean => {
  if (getJsxName(node.openingElement.name) !== "section") {
    return false;
  }
  const className = getClassName(node);
  return Boolean(className && SETTINGS_GROUP_CLASS_PATTERN.test(className) && className.includes("border"));
};

const collectUngroupedSettingsFieldIssues = (
  rootDir: string,
  filePath: string,
  content: string,
  pageSection: TSESTree.JSXElement,
): Issue[] => {
  const issues: Issue[] = [];

  const createUngroupedFieldIssue = (node: TSESTree.JSXElement, componentName: string): Issue | null => {
    const index = getRangeStart(node);
    if (hasExemption(content, index)) {
      return null;
    }
    return createIssue(
      rootDir,
      filePath,
      content,
      node,
      `${componentName} must be nested under SettingsGroup; settings pages must not place fields directly in PageTemplateSection.`,
    );
  };

  const visit = (node: TSESTree.Node): boolean => {
    if (node.type === "JSXElement") {
      const componentName = getJsxName(node.openingElement.name);

      if (componentName && SETTINGS_GROUP_COMPONENTS.has(componentName)) {
        return false;
      }

      if (componentName && SETTINGS_FIELD_COMPONENTS.has(componentName)) {
        const issue = createUngroupedFieldIssue(node, componentName);
        if (issue) issues.push(issue);
        return false;
      }
    }
    return true;
  };

  for (const child of pageSection.children) {
    if (child.type !== "JSXText") {
      traverseWhile(child, visit);
    }
  }

  return issues;
};

const collectJsxElementIssues = (
  rootDir: string,
  filePath: string,
  content: string,
  node: TSESTree.JSXElement,
): Issue[] => {
  const componentName = getJsxName(node.openingElement.name);
  const index = getRangeStart(node);
  if (componentName && FORBIDDEN_COMPONENTS.has(componentName) && !hasExemption(content, index)) {
    return [
      createIssue(
        rootDir,
        filePath,
        content,
        node,
        `${componentName} is not allowed in settings body UI; use PageSection, SettingsGroup, or SettingsFormRow from components/layout/body.`,
      ),
    ];
  }
  if (isRawSectionReimplementingSettingsGroup(node) && !hasExemption(content, index)) {
    return [
      createIssue(
        rootDir,
        filePath,
        content,
        node,
        "Do not reimplement SettingsGroup's border/heading layout with a raw section; use SettingsGroup.",
      ),
    ];
  }
  if (componentName === "PageTemplateSection") {
    return collectUngroupedSettingsFieldIssues(rootDir, filePath, content, node);
  }
  if (
    componentName &&
    DIRTY_REQUIRED_COMPONENTS.has(componentName) &&
    !hasJsxAttribute(node, "dirty") &&
    !hasExemption(content, index)
  ) {
    return [
      createIssue(
        rootDir,
        filePath,
        content,
        node,
        `${componentName} must receive a dirty prop so editable settings fields use the shared unsaved-field contract.`,
      ),
    ];
  }
  return [];
};

const collectEditableAdminSettingsIssues = (
  rootDir: string,
  filePath: string,
  content: string,
  relativePath: string,
  node: TSESTree.JSXElement,
): Issue[] => {
  const componentName = getJsxName(node.openingElement.name);
  if (
    !componentName ||
    !EDITABLE_ADMIN_SETTINGS_FILES.has(relativePath) ||
    hasExemption(content, getRangeStart(node))
  ) {
    return [];
  }
  if (ADMIN_EDIT_DIALOG_PATTERN.test(componentName)) {
    return [
      createIssue(
        rootDir,
        filePath,
        content,
        node,
        "Editable admin settings pages must use SettingsFormPageTemplate page actions instead of edit settings dialogs.",
      ),
    ];
  }
  if (ADMIN_SUMMARY_CARD_PATTERN.test(componentName)) {
    return [
      createIssue(
        rootDir,
        filePath,
        content,
        node,
        "Editable admin settings pages must not use summary-card edit actions; render the settings form inline.",
      ),
    ];
  }
  if (componentName === "SettingField" || componentName === "SettingFieldWithPending") {
    return [
      createIssue(
        rootDir,
        filePath,
        content,
        node,
        "Editable admin settings pages must use SettingsFormRow and group-level apply-state notices instead of read-only SettingField rows.",
      ),
    ];
  }
  return [];
};

const collectForbiddenComponentIssues = (rootDir: string, filePath: string): Issue[] => {
  const content = fs.readFileSync(filePath, "utf8");
  const ast = parseSource(content, filePath);
  const issues: Issue[] = [];
  const relativePath = toRelativePath(rootDir, filePath);

  if (SETTINGS_CARD_FILE_PATTERN.test(relativePath)) {
    issues.push({
      file: relativePath,
      line: 1,
      message:
        "Settings components must use Section or Settings naming; Card naming is reserved for independent surfaces.",
    });
  }

  if (content.includes("features/settings/user/components/dirtyField") || content.includes("./dirtyField")) {
    issues.push({
      file: relativePath,
      line: 1,
      message: "Settings dirty-field helpers must come from components/layout/body, not a Settings-owned helper.",
    });
  }

  traverse(ast, (node) => {
    if (node.type === "JSXElement") {
      issues.push(...collectEditableAdminSettingsIssues(rootDir, filePath, content, relativePath, node));
      issues.push(...collectJsxElementIssues(rootDir, filePath, content, node));
    }
  });

  return issues;
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] => {
  const targetFiles = [
    ...listFiles(rootDir, TARGET_ROOTS),
    ...ADMIN_SETTINGS_FILES.map((file) => path.join(rootDir, file)).filter((file) => fs.existsSync(file)),
  ];
  return targetFiles.flatMap((filePath) => collectForbiddenComponentIssues(rootDir, filePath));
};

if (isCli(import.meta.url)) {
  void runCli(runCheck, "Settings body UI uses approved layout body components.");
}
