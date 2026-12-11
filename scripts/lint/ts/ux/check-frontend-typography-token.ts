import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";

// regex: justified - parses repository source for repository analysis or contract tooling
const TEST_FILE_PATTERN = /\.(?:test|spec|stories)\.tsx?$/;
const EXEMPTION_COMMENT = "lint: typography-scale-exempt -";
const WEAK_EXEMPTION_REASONS = new Set(["todo", "temporary", "temp", "tbd"]);

// regex: justified - parses repository source for repository analysis or contract tooling
const ARBITRARY_TEXT_SIZE_PATTERN = /\btext-\[(\d+(?:\.\d+)?)px\]/g;
const MINIMUM_FLAGGED_PX = 12;

type ContractSpec = {
  path: string;
  requiredSubstrings: string[];
  forbiddenSubstrings: string[];
};

const CONTRACTS: ContractSpec[] = [
  {
    path: "frontend/src/features/chat/messages/components/MessageBody.tsx",
    requiredSubstrings: ["text-body"],
    forbiddenSubstrings: ["text-sm"],
  },
  {
    path: "frontend/src/components/ui/markdown.tsx",
    requiredSubstrings: ["text-body break-words min-w-0", "text-body whitespace-pre-wrap break-all"],
    forbiddenSubstrings: [],
  },
];

const toRepoRelative = (rootDir: string, filePath: string): string =>
  path.relative(rootDir, filePath).replaceAll(path.sep, "/");

const issueAt = (rootDir: string, filePath: string, source: string, position: number, message: string): Issue => {
  const before = source.slice(0, Math.max(position, 0));
  return {
    file: toRepoRelative(rootDir, filePath),
    line: before.split("\n").length,
    column: before.length - before.lastIndexOf("\n"),
    message,
  };
};

export const isInvalidTypographyExemptionReason = (reason: string): boolean => {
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
  return isInvalidTypographyExemptionReason(reason) ? "invalid" : "valid";
};

// A `{/* lint: typography-scale-exempt - ... */}` comment placed as JSX content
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

const findEnclosingJsxElementNode = (node: ts.Node): ts.Node => {
  let current: ts.Node = node;
  while (!ts.isJsxOpeningElement(current) && !ts.isJsxSelfClosingElement(current) && current.parent) {
    current = current.parent;
  }
  return current;
};

const checkStringLikeNode = (
  rootDir: string,
  filePath: string,
  source: ts.SourceFile,
  node: ts.StringLiteral | ts.NoSubstitutionTemplateLiteral | ts.TemplateHead | ts.TemplateMiddle | ts.TemplateTail,
): Issue[] => {
  const issues: Issue[] = [];
  const sourceText = source.getFullText();
  for (const match of node.text.matchAll(ARBITRARY_TEXT_SIZE_PATTERN)) {
    const px = Number(match[1]);
    if (px < MINIMUM_FLAGGED_PX) continue;

    const jsxElementNode = findEnclosingJsxElementNode(node);
    const exemption = exemptionState(source, jsxElementNode);
    if (exemption === "valid") continue;
    if (exemption === "invalid") {
      issues.push(
        issueAt(
          rootDir,
          filePath,
          sourceText,
          node.getStart(),
          `Invalid typography-scale exemption. Use '${EXEMPTION_COMMENT} <stable boundary reason>'.`,
        ),
      );
      continue;
    }

    issues.push(
      issueAt(
        rootDir,
        filePath,
        sourceText,
        node.getStart(),
        `Arbitrary font-size utility "${match[0]}" is at or above the body text floor (${MINIMUM_FLAGGED_PX}px). Use a semantic text-body/text-sm/text-base/text-lg token, or add a '${EXEMPTION_COMMENT} <reason>' comment.`,
      ),
    );
  }
  return issues;
};

const checkFile = (rootDir: string, filePath: string): Issue[] => {
  if (TEST_FILE_PATTERN.test(path.basename(filePath))) return [];
  const sourceText = fs.readFileSync(filePath, "utf8");
  const source = ts.createSourceFile(
    filePath,
    sourceText,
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
      issues.push(...checkStringLikeNode(rootDir, filePath, source, node));
    }
    ts.forEachChild(node, visit);
  };
  ts.forEachChild(source, visit);
  return issues;
};

const checkContract = (rootDir: string, contract: ContractSpec): Issue[] => {
  const filePath = path.join(rootDir, contract.path);
  if (!fs.existsSync(filePath)) return [];
  const source = fs.readFileSync(filePath, "utf8");
  const issues: Issue[] = [];
  for (const required of contract.requiredSubstrings) {
    if (!source.includes(required)) {
      issues.push(
        issueAt(
          rootDir,
          filePath,
          source,
          0,
          `Chat message body must include "${required}" so it keeps rendering at the semantic body text size.`,
        ),
      );
    }
  }
  for (const forbidden of contract.forbiddenSubstrings) {
    const position = source.indexOf(forbidden);
    if (position !== -1) {
      issues.push(
        issueAt(
          rootDir,
          filePath,
          source,
          position,
          `Chat message body must not include "${forbidden}"; use the semantic text-body token instead.`,
        ),
      );
    }
  }
  return issues;
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] => {
  const sourceRoot = path.join(rootDir, "frontend", "src");
  const sourceFiles = collectRepositoryFiles([sourceRoot], { extensions: [".tsx"] });
  const issues = sourceFiles.flatMap((filePath) => checkFile(rootDir, filePath));

  for (const contract of CONTRACTS) {
    issues.push(...checkContract(rootDir, contract));
  }
  return issues;
};

if (isCli(import.meta.url)) {
  void runCli(runCheck, "No chat message typography violations detected in frontend code.");
}
