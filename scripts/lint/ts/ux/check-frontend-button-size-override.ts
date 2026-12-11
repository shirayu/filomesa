import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";

// regex: justified - parses repository source for repository analysis or contract tooling
const TEST_FILE_PATTERN = /\.(?:test|spec|stories)\.tsx?$/;
const EXEMPTION_COMMENT = "lint: button-size-exempt -";
const WEAK_EXEMPTION_REASONS = new Set(["todo", "temporary", "temp", "tbd"]);
const BUTTON_DEFINITION_PATH = "frontend/src/components/ui/button.tsx";

// Matches an explicit square size override (h-N w-N with the same value, or
// size-N) anywhere inside a className string, including template literal
// segments. This is the shape that leaves the Button `size` variant unused.
// regex: justified - parses repository source for repository analysis or contract tooling
const SQUARE_SIZE_OVERRIDE_PATTERN = /\bh-(\d+(?:\.\d+)?)\s+w-\1\b|\bsize-(\d+(?:\.\d+)?)\b/;

// A responsive md: shrink pairing (e.g. "size-11 md:size-9" or
// "h-7 w-7 md:h-6 md:w-6") is an intentional touch-vs-desktop contract, not
// an unowned size override: the base value only applies below the md
// breakpoint. Only flag a fixed size with no responsive counterpart.
// regex: justified - parses repository source for repository analysis or contract tooling
const RESPONSIVE_SIZE_OVERRIDE_PATTERN = /\bmd:h-\d|\bmd:w-\d|\bmd:size-\d/;

const toRepoRelative = (rootDir: string, filePath: string): string =>
  path.relative(rootDir, filePath).replaceAll(path.sep, "/");

const shouldSkip = (rootDir: string, filePath: string): boolean => {
  const relativePath = toRepoRelative(rootDir, filePath);
  return TEST_FILE_PATTERN.test(relativePath) || relativePath === BUTTON_DEFINITION_PATH;
};

export const isInvalidButtonSizeExemptionReason = (reason: string): boolean => {
  const normalizedReason = reason.trim().toLowerCase();
  return normalizedReason.length === 0 || WEAK_EXEMPTION_REASONS.has(normalizedReason);
};

type ExemptionState = "none" | "valid" | "invalid";

const exemptionFromText = (leadingText: string): ExemptionState => {
  const markerIndex = leadingText.lastIndexOf(EXEMPTION_COMMENT);
  if (markerIndex === -1) return "none";

  const reason = leadingText
    .slice(markerIndex + EXEMPTION_COMMENT.length)
    // regex: justified - parses repository source for repository analysis or contract tooling
    .split(/\r?\n/, 1)[0]
    // regex: justified - parses repository source for repository analysis or contract tooling
    .replace(/\*\/$/, "")
    // regex: justified - parses repository source for repository analysis or contract tooling
    .replace(/}$/, "")
    .trim();
  return isInvalidButtonSizeExemptionReason(reason) ? "invalid" : "valid";
};

// A `{/* lint: button-size-exempt - ... */}` comment placed as JSX content
// immediately before the element is parsed as a sibling JsxExpression, not as
// leading trivia on the element node, so it needs its own lookup among the
// enclosing JsxElement/JsxFragment's children.
const jsxSiblingExemption = (node: ts.Node): ExemptionState => {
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
      return exemptionFromText(sibling.getText());
    }
    return "none";
  }
  return "none";
};

const exemptionState = (source: ts.SourceFile, node: ts.Node): ExemptionState => {
  const fullText = source.getFullText();
  const comments = ts.getLeadingCommentRanges(fullText, node.getFullStart()) ?? [];
  const leadingText = comments.map((comment) => fullText.slice(comment.pos, comment.end)).join("\n");
  const leadingResult = exemptionFromText(leadingText);
  if (leadingResult !== "none") return leadingResult;
  return jsxSiblingExemption(node);
};

const isButtonTagName = (tagName: ts.JsxTagNameExpression): boolean =>
  ts.isIdentifier(tagName) && tagName.text === "Button";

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

const findClassNameAttribute = (attributes: ts.JsxAttributes): ts.JsxAttribute | undefined => {
  for (const attr of attributes.properties) {
    if (ts.isJsxAttribute(attr) && ts.isIdentifier(attr.name) && attr.name.text === "className") return attr;
  }
  return undefined;
};

const findSquareSizeOverride = (classNameAttr: ts.JsxAttribute): string | null => {
  const initializer = classNameAttr.initializer;
  if (!initializer) return null;

  const valueNode = ts.isJsxExpression(initializer) ? initializer.expression : initializer;
  if (!valueNode) return null;

  const texts = collectStringLiteralTexts(valueNode);
  const hasResponsiveShrink = texts.some((text) => RESPONSIVE_SIZE_OVERRIDE_PATTERN.test(text));
  if (hasResponsiveShrink) return null;

  for (const text of texts) {
    const match = SQUARE_SIZE_OVERRIDE_PATTERN.exec(text);
    if (match) return match[0];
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

const checkJsxElement = (
  node: ts.JsxOpeningElement | ts.JsxSelfClosingElement,
  rootDir: string,
  filePath: string,
  source: ts.SourceFile,
): Issue[] => {
  if (!isButtonTagName(node.tagName)) return [];

  const classNameAttr = findClassNameAttribute(node.attributes);
  if (!classNameAttr) return [];

  const override = findSquareSizeOverride(classNameAttr);
  if (!override) return [];

  const exemption = exemptionState(source, node);
  if (exemption === "invalid") {
    return [
      issueAt(
        rootDir,
        filePath,
        source,
        node,
        `Invalid button-size exemption. Use '${EXEMPTION_COMMENT} <stable boundary reason>'.`,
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
      `<Button> className overrides its rendered size with "${override}" instead of the \`size\` variant. Use the icon/icon-sm/icon-lg size variant so Button owns the rendered size.`,
    ),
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
  const sourceRoot = path.join(rootDir, "frontend", "src");
  return collectRepositoryFiles([sourceRoot], { extensions: [".tsx"] }).flatMap((filePath) =>
    checkFile(rootDir, filePath),
  );
};

if (isCli(import.meta.url)) {
  void runCli(runCheck, "No Button size-override violations detected in frontend code.");
}
