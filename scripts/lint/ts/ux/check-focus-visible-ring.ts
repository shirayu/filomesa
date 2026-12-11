import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";

// regex: justified - parses repository source for repository analysis or contract tooling
const TEST_FILE_PATTERN = /\.(?:test|spec|stories)\.tsx?$/;
const EXEMPTION_COMMENT = "lint: focus-visible-exempt -";
const WEAK_EXEMPTION_REASONS = new Set(["todo", "temporary", "temp", "tbd"]);

// A bare `focus:ring*` utility shows the ring on mouse click too, which reads
// as visual noise. `focus-visible:ring*` shows it for keyboard focus only,
// matching how the rest of the interactive components in this repo behave.
// regex: justified - parses repository source for repository analysis or contract tooling
const RAW_FOCUS_RING_PATTERN = /(?<!-visible)\bfocus:ring(?:-[\w/[\]]+)*\b/;

const toRepoRelative = (rootDir: string, filePath: string): string =>
  path.relative(rootDir, filePath).replaceAll(path.sep, "/");

const shouldSkip = (rootDir: string, filePath: string): boolean =>
  TEST_FILE_PATTERN.test(toRepoRelative(rootDir, filePath));

export const isInvalidFocusVisibleExemptionReason = (reason: string): boolean => {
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
  return isInvalidFocusVisibleExemptionReason(reason) ? "invalid" : "valid";
};

const commentsBefore = (source: ts.SourceFile, node: ts.Node): ExemptionState => {
  const fullText = source.getFullText();
  const comments = ts.getLeadingCommentRanges(fullText, node.getFullStart()) ?? [];
  const leadingText = comments.map((comment) => fullText.slice(comment.pos, comment.end)).join("\n");
  return exemptionFromText(leadingText);
};

// A leading `// lint: focus-visible-exempt - ...` comment placed right before
// a JSX element is parsed as leading trivia on the enclosing
// JsxOpeningElement/JsxSelfClosingElement, not on the nested className string
// literal, so exemption lookup must walk up to that ancestor.
const exemptionState = (source: ts.SourceFile, node: ts.Node): ExemptionState => {
  const direct = commentsBefore(source, node);
  if (direct !== "none") return direct;

  let current: ts.Node | undefined = node;
  while (current) {
    if (ts.isJsxOpeningElement(current) || ts.isJsxSelfClosingElement(current)) {
      return commentsBefore(source, current);
    }
    current = current.parent;
  }
  return "none";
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

const checkStringLikeLiteral = (
  node: ts.StringLiteral | ts.NoSubstitutionTemplateLiteral | ts.TemplateHead | ts.TemplateMiddle | ts.TemplateTail,
  rootDir: string,
  filePath: string,
  source: ts.SourceFile,
): Issue[] => {
  const match = RAW_FOCUS_RING_PATTERN.exec(node.text);
  if (!match) return [];

  const exemption = exemptionState(source, node);
  if (exemption === "invalid") {
    return [
      issueAt(
        rootDir,
        filePath,
        source,
        node,
        `Invalid focus-visible exemption. Use '${EXEMPTION_COMMENT} <stable boundary reason>'.`,
      ),
    ];
  }
  if (exemption === "valid") return [];

  return [
    issueAt(
      rootDir,
      filePath,
      source,
      node,
      `Found "${match[0]}" without a focus-visible: prefix. Use focus-visible:ring-* so the ring only shows for keyboard focus, matching Dialog/Sheet/Popover close buttons.`,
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
    filePath.endsWith(".tsx") ? ts.ScriptKind.TSX : ts.ScriptKind.TS,
  );

  const issues: Issue[] = [];
  const visit = (node: ts.Node): void => {
    if (
      ts.isStringLiteral(node) ||
      ts.isNoSubstitutionTemplateLiteral(node) ||
      ts.isTemplateHead(node) ||
      ts.isTemplateMiddle(node) ||
      ts.isTemplateTail(node)
    ) {
      issues.push(...checkStringLikeLiteral(node, rootDir, filePath, source));
    }
    ts.forEachChild(node, visit);
  };
  ts.forEachChild(source, visit);
  return issues;
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] => {
  const sourceRoot = path.join(rootDir, "frontend", "src");
  return collectRepositoryFiles([sourceRoot], { extensions: [".ts", ".tsx"] }).flatMap((filePath) =>
    checkFile(rootDir, filePath),
  );
};

if (isCli(import.meta.url)) {
  void runCli(runCheck, "No raw focus:ring utilities detected in frontend code.");
}
