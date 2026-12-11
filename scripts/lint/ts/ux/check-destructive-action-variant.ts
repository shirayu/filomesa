import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";
import { checkIntentAlertDialogActions } from "../../../packages/ux/intent_alert_dialog_action_variant";

// regex: justified - parses repository source for repository analysis or contract tooling
const TEST_FILE_PATTERN = /\.(?:test|spec|stories)\.tsx?$/;
const EXEMPTION_COMMENT = "lint: destructive-action-variant-exempt -";
const WEAK_EXEMPTION_REASONS = new Set(["todo", "temporary", "temp", "tbd"]);
// regex: justified - parses repository source for repository analysis or contract tooling
const DESTRUCTIVE_TEXT_PATTERN = /\b(?:delete|remove|destroy|revoke|deactivate)\b/i;
// regex: justified - parses repository source for repository analysis or contract tooling
const DESTRUCTIVE_HANDLER_PATTERN = /^(?:on|handle)?(?:delete|remove)(?:selected|all)?$/i;
// regex: justified - parses repository source for repository analysis or contract tooling
const DESTRUCTIVE_COMPONENT_PATTERN = /(?:delete|remove)(?:button|control)?$/i;
const DESTRUCTIVE_ICON_NAMES = new Set(["Delete", "Trash", "Trash2"]);
// regex: justified - parses repository source for repository analysis or contract tooling
const CONFIRMATION_STATE_PATTERN = /^set[A-Z].*(?:Open|Dialog|Confirm)$/;
const CONFIRMATION_CALLBACK_NAMES = new Set(["onConfirmAction"]);

type ExemptionState = "none" | "valid" | "invalid";

const toRepoRelative = (rootDir: string, filePath: string): string =>
  path.relative(rootDir, filePath).replaceAll(path.sep, "/");

const issueAt = (rootDir: string, filePath: string, source: ts.SourceFile, node: ts.Node, message: string): Issue => {
  const { line, character } = source.getLineAndCharacterOfPosition(node.getStart(source));
  return {
    file: toRepoRelative(rootDir, filePath),
    line: line + 1,
    column: character + 1,
    message,
  };
};

export const isInvalidDestructiveActionExemptionReason = (reason: string): boolean => {
  const normalizedReason = reason.trim().toLowerCase();
  return normalizedReason.length === 0 || WEAK_EXEMPTION_REASONS.has(normalizedReason);
};

const exemptionFromText = (leadingText: string): ExemptionState => {
  const markerIndex = leadingText.lastIndexOf(EXEMPTION_COMMENT);
  if (markerIndex === -1) return "none";

  const reason = leadingText
    .slice(markerIndex + EXEMPTION_COMMENT.length)
    // regex: justified - parses repository source for repository analysis or contract tooling
    .split(/\r?\n/, 1)[0]
    .trim()
    // regex: justified - parses repository source for repository analysis or contract tooling
    .replace(/}$/, "")
    .trim()
    // regex: justified - parses repository source for repository analysis or contract tooling
    .replace(/\*\/$/, "")
    .trim();
  return isInvalidDestructiveActionExemptionReason(reason) ? "invalid" : "valid";
};

const commentsBefore = (source: ts.SourceFile, node: ts.Node): ExemptionState => {
  const fullText = source.getFullText();
  const comments = ts.getLeadingCommentRanges(fullText, node.getFullStart()) ?? [];
  const leadingText = comments.map((comment) => fullText.slice(comment.pos, comment.end)).join("\n");
  return exemptionFromText(leadingText);
};

// A `{/* lint: destructive-action-variant-exempt - ... */}` comment placed as
// JSX content immediately before the element is parsed as a sibling
// JsxExpression, not as leading trivia on the element node, so it needs its
// own lookup among the enclosing JsxElement/JsxFragment's children.
const jsxSiblingExemption = (node: ts.Node): ExemptionState => {
  const container = node.parent;
  if (!ts.isJsxElement(container) && !ts.isJsxFragment(container)) return "none";

  const children = container.children;
  const index = children.indexOf(node as ts.JsxChild);
  if (index <= 0) return "none";

  for (let i = index - 1; i >= 0; i--) {
    const sibling = children[i];
    if (ts.isJsxText(sibling)) {
      if (sibling.text.trim().length > 0) return "none";
      continue;
    }
    if (ts.isJsxExpression(sibling) && sibling.expression === undefined) {
      return exemptionFromText(sibling.getText());
    }
    return "none";
  }
  return "none";
};

const exemptionState = (source: ts.SourceFile, node: ts.Node): ExemptionState => {
  const direct = commentsBefore(source, node);
  if (direct !== "none") return direct;
  const sibling = jsxSiblingExemption(node);
  if (sibling !== "none") return sibling;
  let current: ts.Node | undefined = node.parent;
  while (current) {
    if (ts.isJsxElement(current) || ts.isJsxSelfClosingElement(current)) return commentsBefore(source, current);
    current = current.parent;
  }
  return "none";
};

const staticAttributeText = (attribute: ts.JsxAttribute): string | undefined => {
  if (!attribute.initializer) return "";
  if (ts.isStringLiteral(attribute.initializer)) return attribute.initializer.text;
  if (
    ts.isJsxExpression(attribute.initializer) &&
    attribute.initializer.expression &&
    (ts.isStringLiteral(attribute.initializer.expression) ||
      ts.isNoSubstitutionTemplateLiteral(attribute.initializer.expression))
  ) {
    return attribute.initializer.expression.text;
  }
  return undefined;
};

const jsxAttributes = (element: ts.JsxElement | ts.JsxSelfClosingElement): ts.JsxAttribute[] => {
  const attributes = ts.isJsxElement(element) ? element.openingElement.attributes : element.attributes;
  return attributes.properties.filter(ts.isJsxAttribute);
};

const jsxAttributeName = (attribute: ts.JsxAttribute): string =>
  ts.isIdentifier(attribute.name) ? attribute.name.text : attribute.name.getText();

const jsxTagName = (element: ts.JsxElement | ts.JsxSelfClosingElement): string | undefined => {
  const tagName = ts.isJsxElement(element) ? element.openingElement.tagName : element.tagName;
  return ts.isIdentifier(tagName) ? tagName.text : undefined;
};

const containsDestructiveIcon = (element: ts.JsxElement | ts.JsxSelfClosingElement): boolean => {
  let found = false;
  const visit = (node: ts.Node): void => {
    if (found) return;
    if (
      (ts.isJsxElement(node) || ts.isJsxSelfClosingElement(node)) &&
      DESTRUCTIVE_ICON_NAMES.has(jsxTagName(node) ?? "")
    ) {
      found = true;
      return;
    }
    ts.forEachChild(node, visit);
  };
  ts.forEachChild(element, visit);
  return found;
};

const identifierNames = (node: ts.Node): string[] => {
  const names: string[] = [];
  const visit = (current: ts.Node): void => {
    if (ts.isIdentifier(current)) names.push(current.text);
    ts.forEachChild(current, visit);
  };
  visit(node);
  return names;
};

const enclosingFunctionNames = (node: ts.Node): string[] => {
  const names: string[] = [];
  let current: ts.Node | undefined = node.parent;
  while (current) {
    if (ts.isFunctionDeclaration(current) || ts.isMethodDeclaration(current)) {
      if (current.name && ts.isIdentifier(current.name)) names.push(current.name.text);
    }
    if (ts.isArrowFunction(current) || ts.isFunctionExpression(current)) {
      const declaration = current.parent;
      if (ts.isVariableDeclaration(declaration) && ts.isIdentifier(declaration.name)) names.push(declaration.name.text);
    }
    current = current.parent;
  }
  return names;
};

const callbackNode = (attribute: ts.JsxAttribute): ts.Node | undefined => {
  if (!attribute.initializer || !ts.isJsxExpression(attribute.initializer)) return undefined;
  return attribute.initializer.expression;
};

const isConfirmationTrigger = (
  element: ts.JsxElement | ts.JsxSelfClosingElement,
  rootDir: string,
  filePath: string,
): boolean => {
  const clickAttribute = jsxAttributes(element).find((attribute) => jsxAttributeName(attribute) === "onClick");
  const callback = clickAttribute ? callbackNode(clickAttribute) : undefined;
  if (!callback) return false;

  const names = identifierNames(callback);
  if (names.some((name) => CONFIRMATION_CALLBACK_NAMES.has(name) || CONFIRMATION_STATE_PATTERN.test(name))) return true;

  const relativePath = toRepoRelative(rootDir, filePath);
  return relativePath.endsWith("/ActivityLogPanel.tsx") && names.includes("onClear");
};

const hasAncestorJsxTag = (element: ts.Node, tagName: string): boolean => {
  let current: ts.Node | undefined = element.parent;
  while (current) {
    if ((ts.isJsxElement(current) || ts.isJsxSelfClosingElement(current)) && jsxTagName(current) === tagName) {
      return true;
    }
    current = current.parent;
  }
  return false;
};

const hasDestructiveSignal = (element: ts.JsxElement | ts.JsxSelfClosingElement): boolean => {
  if (containsDestructiveIcon(element)) return true;

  const attributes = jsxAttributes(element);
  if (
    attributes.some((attribute) => {
      const name = jsxAttributeName(attribute);
      const text = staticAttributeText(attribute);
      return (
        ["aria-label", "title", "data-testid"].includes(name) &&
        text !== undefined &&
        DESTRUCTIVE_TEXT_PATTERN.test(text)
      );
    })
  ) {
    return true;
  }

  const clickAttribute = attributes.find((attribute) => jsxAttributeName(attribute) === "onClick");
  if (clickAttribute) {
    const callback = callbackNode(clickAttribute);
    if (
      callback &&
      identifierNames(callback).some(
        (name) => DESTRUCTIVE_HANDLER_PATTERN.test(name) && (name !== "onRemove" || containsDestructiveIcon(element)),
      )
    ) {
      return true;
    }
  }

  return enclosingFunctionNames(element).some((name) => DESTRUCTIVE_COMPONENT_PATTERN.test(name));
};

const variantValue = (element: ts.JsxElement | ts.JsxSelfClosingElement): string | null | undefined => {
  const variant = jsxAttributes(element).find((attribute) => jsxAttributeName(attribute) === "variant");
  return variant ? staticAttributeText(variant) : null;
};

const checkButton = (
  rootDir: string,
  filePath: string,
  source: ts.SourceFile,
  element: ts.JsxElement | ts.JsxSelfClosingElement,
): Issue[] => {
  if (jsxTagName(element) !== "Button" || !hasDestructiveSignal(element)) return [];
  if (isConfirmationTrigger(element, rootDir, filePath)) return [];
  if (hasAncestorJsxTag(element, "ModelTableSelectionActionBar")) return [];

  const variant = variantValue(element);
  if (variant === undefined) return [];
  if (variant === "destructive") return [];

  const exemption = exemptionState(source, element);
  if (exemption === "valid") return [];
  if (exemption === "invalid") {
    return [
      issueAt(
        rootDir,
        filePath,
        source,
        element,
        `Invalid destructive action variant exemption. Use '${EXEMPTION_COMMENT} <stable boundary reason>'.`,
      ),
    ];
  }

  return [
    issueAt(
      rootDir,
      filePath,
      source,
      element,
      'Destructive actions must use variant="destructive" so delete/remove controls keep the shared destructive affordance.',
    ),
  ];
};

const checkFile = (rootDir: string, filePath: string): Issue[] => {
  if (TEST_FILE_PATTERN.test(path.basename(filePath))) return [];
  const source = ts.createSourceFile(
    filePath,
    fs.readFileSync(filePath, "utf8"),
    ts.ScriptTarget.Latest,
    true,
    filePath.endsWith(".tsx") ? ts.ScriptKind.TSX : ts.ScriptKind.TS,
  );
  const issues: Issue[] = [];
  const visit = (node: ts.Node): void => {
    if (ts.isJsxElement(node) || ts.isJsxSelfClosingElement(node)) {
      issues.push(...checkButton(rootDir, filePath, source, node));
      issues.push(...checkIntentAlertDialogActions(rootDir, filePath, source, node));
    }
    ts.forEachChild(node, visit);
  };
  ts.forEachChild(source, visit);
  return issues;
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] => {
  const sourceRoot = path.join(rootDir, "frontend", "src");
  if (!fs.existsSync(sourceRoot)) return [];
  return collectRepositoryFiles([sourceRoot], { extensions: [".ts", ".tsx"] }).flatMap((filePath) =>
    checkFile(rootDir, filePath),
  );
};

if (isCli(import.meta.url)) {
  void runCli(runCheck, 'Destructive actions use variant="destructive".');
}
