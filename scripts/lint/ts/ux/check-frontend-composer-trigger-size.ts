import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";

// regex: justified - parses repository source for repository analysis or contract tooling
const TEST_FILE_PATTERN = /\.(?:test|spec|stories)\.tsx?$/;
const EXEMPTION_COMMENT = "lint: composer-trigger-size-exempt -";
// The pre-existing `check-frontend-button-size-override.ts` already reviews
// and permits fixed-size Button overrides across the whole frontend under
// this marker. Accepting it here too avoids re-litigating already-approved
// Button overrides (e.g. attachment preview badges) under a second,
// composer-only exemption name.
const LEGACY_BUTTON_EXEMPTION_COMMENT = "lint: button-size-exempt -";
const WEAK_EXEMPTION_REASONS = new Set(["todo", "temporary", "temp", "tbd"]);
const COMPOSER_COMPONENTS_DIR = "frontend/src/features/chat/components";
const SIZED_TAG_NAMES = new Set(["Button", "SelectTrigger"]);

// The composer's top-level icon trigger inventory renders at `icon-lg`. This
// is the single owned expectation for that inventory; do not mirror it in
// docs.
const EXPECTED_TOP_LEVEL_TRIGGER_SIZE = "icon-lg";
const TOP_LEVEL_TRIGGER_FILES = new Set([
  "ComposerAttachMenu.tsx",
  "RoleSelector.tsx",
  "GenerationParameterPopover.tsx",
  "ChatActions.tsx",
]);

// The reasoning-effort SelectTrigger is a compact 2x2 meter indicator, not a
// single icon button, so it is intentionally excluded from the composer's
// icon-trigger size convention: aligning it to that convention would distort
// the meter's own proportions.
const NON_ICON_TRIGGER_FILE_EXEMPTIONS: ReadonlyMap<string, ReadonlySet<string>> = new Map([
  ["ReasoningEffortSelector.tsx", new Set(["SelectTrigger"])],
]);

// Button always renders both dimensions from its `size` variant, so only a
// matched h-N w-N square pair (or size-N) indicates the variant was bypassed
// for a fixed icon size; a lone h-N/w-N on a Button is routine non-square
// sizing (e.g. a pagination button's min-width) and is not a composer-icon
// concern. This mirrors check-frontend-button-size-override.ts.
// regex: justified - parses repository source for repository analysis or contract tooling
const BUTTON_FIXED_SIZE_OVERRIDE_PATTERN = /\bh-(\d+(?:\.\d+)?)\s+w-\1\b|\bsize-(\d+(?:\.\d+)?)\b/;

// SelectTrigger has no `size` variant to bypass, so any fixed height/width
// utility on a composer SelectTrigger (even standalone, like `h-8` paired
// with `w-fit`) is itself the size override this checker looks for.
const SELECT_TRIGGER_FIXED_SIZE_OVERRIDE_PATTERN =
  // regex: justified - parses repository source for repository analysis or contract tooling
  /\bh-(\d+(?:\.\d+)?)\b|\bw-(\d+(?:\.\d+)?)\b|\bsize-(\d+(?:\.\d+)?)\b/;

// regex: justified - parses repository source for repository analysis or contract tooling
const RESPONSIVE_SIZE_OVERRIDE_PATTERN = /\bmd:h-\d|\bmd:w-\d|\bmd:size-\d/;

const toRepoRelative = (rootDir: string, filePath: string): string =>
  path.relative(rootDir, filePath).replaceAll(path.sep, "/");

const shouldSkip = (rootDir: string, filePath: string): boolean => {
  const relativePath = toRepoRelative(rootDir, filePath);
  return TEST_FILE_PATTERN.test(relativePath) || !relativePath.startsWith(`${COMPOSER_COMPONENTS_DIR}/`);
};

export const isInvalidComposerTriggerSizeExemptionReason = (reason: string): boolean => {
  const normalizedReason = reason.trim().toLowerCase();
  return normalizedReason.length === 0 || WEAK_EXEMPTION_REASONS.has(normalizedReason);
};

type ExemptionState = "none" | "valid" | "invalid";

const exemptionFromText = (leadingText: string, markers: readonly string[]): ExemptionState => {
  for (const marker of markers) {
    const markerIndex = leadingText.lastIndexOf(marker);
    if (markerIndex === -1) continue;

    const reason = leadingText
      .slice(markerIndex + marker.length)
      // regex: justified - parses repository source for repository analysis or contract tooling
      .split(/\r?\n/, 1)[0]
      // regex: justified - parses repository source for repository analysis or contract tooling
      .replace(/\*\/$/, "")
      // regex: justified - parses repository source for repository analysis or contract tooling
      .replace(/}$/, "")
      .trim();
    return isInvalidComposerTriggerSizeExemptionReason(reason) ? "invalid" : "valid";
  }
  return "none";
};

const jsxSiblingExemption = (node: ts.Node, markers: readonly string[]): ExemptionState => {
  const jsxChild = ts.isJsxOpeningElement(node) ? node.parent : node;
  const container = jsxChild.parent;
  if (!ts.isJsxElement(container) && !ts.isJsxFragment(container)) return "none";

  const children = container.children;
  const index = children.indexOf(jsxChild as ts.JsxChild);
  if (index <= 0) return "none";

  for (let i = index - 1; i >= 0; i--) {
    const sibling = children[i];
    if (ts.isJsxText(sibling)) {
      if (sibling.text.trim().length > 0) return "none";
      continue;
    }
    if (ts.isJsxExpression(sibling) && sibling.expression === undefined) {
      return exemptionFromText(sibling.getText(), markers);
    }
    return "none";
  }
  return "none";
};

const exemptionState = (source: ts.SourceFile, node: ts.Node, markers: readonly string[]): ExemptionState => {
  const fullText = source.getFullText();
  const comments = ts.getLeadingCommentRanges(fullText, node.getFullStart()) ?? [];
  const leadingText = comments.map((comment) => fullText.slice(comment.pos, comment.end)).join("\n");
  const leadingResult = exemptionFromText(leadingText, markers);
  if (leadingResult !== "none") return leadingResult;
  return jsxSiblingExemption(node, markers);
};

const sizedTagName = (tagName: ts.JsxTagNameExpression): string | null =>
  ts.isIdentifier(tagName) && SIZED_TAG_NAMES.has(tagName.text) ? tagName.text : null;

const collectStringLiteralTexts = (node: ts.Node): string[] => {
  const texts: string[] = [];
  const visit = (child: ts.Node): void => {
    if (ts.isStringLiteral(child) || ts.isNoSubstitutionTemplateLiteral(child)) {
      texts.push(child.text);
    } else if (ts.isTemplateExpression(child)) {
      texts.push(child.head.text);
      for (const span of child.templateSpans) texts.push(span.literal.text);
    }
    ts.forEachChild(child, visit);
  };
  visit(node);
  return texts;
};

const findAttribute = (attributes: ts.JsxAttributes, name: string): ts.JsxAttribute | undefined => {
  for (const attr of attributes.properties) {
    if (ts.isJsxAttribute(attr) && ts.isIdentifier(attr.name) && attr.name.text === name) return attr;
  }
  return undefined;
};

const findFixedSizeOverride = (classNameAttr: ts.JsxAttribute, tagName: string): string | null => {
  const initializer = classNameAttr.initializer;
  if (!initializer) return null;

  const valueNode = ts.isJsxExpression(initializer) ? initializer.expression : initializer;
  if (!valueNode) return null;

  const texts = collectStringLiteralTexts(valueNode);
  const hasResponsiveShrink = texts.some((text) => RESPONSIVE_SIZE_OVERRIDE_PATTERN.test(text));
  if (hasResponsiveShrink) return null;

  const pattern =
    tagName === "Button" ? BUTTON_FIXED_SIZE_OVERRIDE_PATTERN : SELECT_TRIGGER_FIXED_SIZE_OVERRIDE_PATTERN;
  for (const text of texts) {
    const match = pattern.exec(text);
    if (match) return match[0];
  }
  return null;
};

const stringAttributeValue = (attr: ts.JsxAttribute): string | null => {
  const initializer = attr.initializer;
  if (!initializer) return null;
  if (ts.isStringLiteral(initializer)) return initializer.text;
  if (ts.isJsxExpression(initializer) && initializer.expression && ts.isStringLiteral(initializer.expression)) {
    return initializer.expression.text;
  }
  return null;
};

const issueAt = (rootDir: string, filePath: string, source: ts.SourceFile, node: ts.Node, message: string): Issue => {
  const { line, character } = source.getLineAndCharacterOfPosition(node.getStart(source));
  return {
    file: toRepoRelative(rootDir, filePath),
    line: line + 1,
    column: character + 1,
    message,
  };
};

const checkClassNameOverride = (
  node: ts.JsxOpeningElement | ts.JsxSelfClosingElement,
  tagName: string,
  rootDir: string,
  filePath: string,
  source: ts.SourceFile,
): Issue[] => {
  const fileName = path.basename(toRepoRelative(rootDir, filePath));
  if (NON_ICON_TRIGGER_FILE_EXEMPTIONS.get(fileName)?.has(tagName)) return [];

  const classNameAttr = findAttribute(node.attributes, "className");
  if (!classNameAttr) return [];

  const override = findFixedSizeOverride(classNameAttr, tagName);
  if (!override) return [];

  // The legacy button-size-exempt marker only ever reviewed Button
  // overrides; SelectTrigger has no such prior art, so it must use the
  // composer-specific marker.
  const acceptedMarkers =
    tagName === "Button" ? [EXEMPTION_COMMENT, LEGACY_BUTTON_EXEMPTION_COMMENT] : [EXEMPTION_COMMENT];
  const exemption = exemptionState(source, node, acceptedMarkers);
  if (exemption === "invalid") {
    return [
      issueAt(
        rootDir,
        filePath,
        source,
        node,
        `Invalid composer-trigger-size exemption. Use '${EXEMPTION_COMMENT} <stable boundary reason>'.`,
      ),
    ];
  }
  if (exemption === "valid") return [];

  return [
    issueAt(
      rootDir,
      filePath,
      source,
      classNameAttr,
      `<${tagName}> className overrides its rendered size with "${override}" in a composer trigger. Use the ` +
        "Button size variant or a shared token so the trigger's rendered size stays owned, not a per-element className.",
    ),
  ];
};

const checkTopLevelTriggerSize = (
  node: ts.JsxOpeningElement | ts.JsxSelfClosingElement,
  tagName: string,
  rootDir: string,
  filePath: string,
  source: ts.SourceFile,
): Issue[] => {
  const relativePath = toRepoRelative(rootDir, filePath);
  const fileName = path.basename(relativePath);
  if (tagName !== "Button" || !TOP_LEVEL_TRIGGER_FILES.has(fileName)) return [];

  const sizeAttr = findAttribute(node.attributes, "size");
  if (!sizeAttr) return [];

  const sizeValue = stringAttributeValue(sizeAttr);
  if (sizeValue === null || sizeValue === EXPECTED_TOP_LEVEL_TRIGGER_SIZE) return [];

  const exemption = exemptionState(source, node, [EXEMPTION_COMMENT]);
  if (exemption === "invalid") {
    return [
      issueAt(
        rootDir,
        filePath,
        source,
        node,
        `Invalid composer-trigger-size exemption. Use '${EXEMPTION_COMMENT} <stable boundary reason>'.`,
      ),
    ];
  }
  if (exemption === "valid") return [];

  return [
    issueAt(
      rootDir,
      filePath,
      source,
      sizeAttr,
      `<Button size="${sizeValue}"> in ${fileName} disagrees with the composer top-level trigger inventory ` +
        `("${EXPECTED_TOP_LEVEL_TRIGGER_SIZE}"). Use size="${EXPECTED_TOP_LEVEL_TRIGGER_SIZE}" to keep the ` +
        "composer's icon triggers a uniform rendered size.",
    ),
  ];
};

const checkJsxElement = (
  node: ts.JsxOpeningElement | ts.JsxSelfClosingElement,
  rootDir: string,
  filePath: string,
  source: ts.SourceFile,
): Issue[] => {
  const tagName = sizedTagName(node.tagName);
  if (!tagName) return [];

  return [
    ...checkClassNameOverride(node, tagName, rootDir, filePath, source),
    ...checkTopLevelTriggerSize(node, tagName, rootDir, filePath, source),
  ];
};

const checkFile = (rootDir: string, filePath: string): Issue[] => {
  if (shouldSkip(rootDir, filePath)) return [];
  const source = ts.createSourceFile(
    filePath,
    fs.readFileSync(filePath, "utf8"),
    ts.ScriptTarget.Latest,
    true,
    ts.ScriptKind.TSX,
  );

  const issues: Issue[] = [];
  const visit = (node: ts.Node): void => {
    if (ts.isJsxSelfClosingElement(node) || ts.isJsxOpeningElement(node)) {
      issues.push(...checkJsxElement(node, rootDir, filePath, source));
    }
    ts.forEachChild(node, visit);
  };
  ts.forEachChild(source, visit);
  return issues;
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] => {
  const sourceRoot = path.join(rootDir, COMPOSER_COMPONENTS_DIR);
  return collectRepositoryFiles([sourceRoot], { extensions: [".tsx"] }).flatMap((filePath) =>
    checkFile(rootDir, filePath),
  );
};

if (isCli(import.meta.url)) {
  void runCli(runCheck, "No composer trigger size violations detected in frontend code.");
}
