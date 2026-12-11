import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../../lib/lint-runner";
import { normalize } from "./candidates";

export { normalize };

export const POLICY_PATH = "config/policy/semantic-types.json";

// The generated semantic-types module is the only sanctioned construction site for branded
// identifiers; checks that police brand construction (SEMTYP003, SEMTYP011, SEMTYP012) exempt it.
export const CONVERSION_MODULE = "frontend/src/types/semantic-types.gen.ts";

// regex: justified - parses repository source for repository analysis or contract tooling
const isIdentifierPart = (char: string): boolean => /[A-Za-z0-9_-]/.test(char);
const isHorizontalWhitespace = (char: string): boolean => char === " " || char === "\t";

export interface ExemptionDirective {
  readonly reason: string;
  readonly start: number;
  readonly commentStart: number;
  readonly commentEnd: number;
}

const skipHorizontalWhitespace = (body: string, from: number): number => {
  let cursor = from;
  while (cursor < body.length && isHorizontalWhitespace(body[cursor])) cursor += 1;
  return cursor;
};

/**
 * Attempts to parse a `lint:<tag> - <reason>` directive with the marker (`lint:`) starting
 * exactly at `markerIndex`. Returns undefined if this marker occurrence is not a directive:
 * `lint:` must sit at a token boundary, the tag must match `tag` exactly (no
 * prefix/suffix/identifier-char extension), and a `-` separator followed by at least one
 * horizontal whitespace character must be present immediately after the tag (whitespace
 * after the separator is what distinguishes it from a hyphen-joined tag suffix typo, since
 * tags themselves may contain hyphens).
 */
const matchDirectiveAtMarker = (
  body: string,
  tag: string,
  markerIndex: number,
): { readonly reason: string } | undefined => {
  const before = markerIndex > 0 ? body[markerIndex - 1] : undefined;
  if (before !== undefined && isIdentifierPart(before)) return undefined;

  const tagStart = skipHorizontalWhitespace(body, markerIndex + "lint:".length);
  if (body.slice(tagStart, tagStart + tag.length) !== tag) return undefined;
  const tagEnd = tagStart + tag.length;
  const after = tagEnd < body.length ? body[tagEnd] : undefined;
  if (after !== undefined && isIdentifierPart(after) && after !== "-") return undefined;

  const dashIndex = skipHorizontalWhitespace(body, tagEnd);
  if (body[dashIndex] !== "-") return undefined;
  const reasonStart = dashIndex + 1;
  if (!isHorizontalWhitespace(body[reasonStart])) return undefined;

  return { reason: body.slice(skipHorizontalWhitespace(body, reasonStart)).trim() };
};

/**
 * Parses a single line comment body (text after `//`, without the marker itself) for a
 * `lint:<tag> - <reason>` directive, trying every `lint:` occurrence until one matches.
 */
const parseDirectiveInBody = (
  body: string,
  tag: string,
): { readonly tagOffset: number; readonly reason: string } | undefined => {
  let searchFrom = 0;
  while (searchFrom <= body.length) {
    const markerIndex = body.indexOf("lint:", searchFrom);
    if (markerIndex === -1) return undefined;
    searchFrom = markerIndex + 1;
    const match = matchDirectiveAtMarker(body, tag, markerIndex);
    if (match) return { tagOffset: markerIndex, reason: match.reason };
  }
  return undefined;
};

const collectCommentRanges = (sourceFile: ts.SourceFile): readonly ts.CommentRange[] => {
  const seen = new Map<number, ts.CommentRange>();
  const record = (ranges: readonly ts.CommentRange[] | undefined): void => {
    for (const range of ranges ?? []) seen.set(range.pos, range);
  };
  const visit = (node: ts.Node): void => {
    record(ts.getLeadingCommentRanges(sourceFile.text, node.getFullStart()));
    record(ts.getTrailingCommentRanges(sourceFile.text, node.getEnd()));
    ts.forEachChild(node, visit);
  };
  record(ts.getLeadingCommentRanges(sourceFile.text, 0));
  visit(sourceFile);
  return [...seen.values()];
};

/**
 * Enumerates exemption directives from every single-line (`//`) comment the AST attributes
 * to `sourceFile`, found by walking every node's leading/trailing comment ranges (a raw
 * `ts.Scanner.scan()` pass desyncs on template literals and other parser-context-dependent
 * lexing, silently dropping real comments — see anti-pattern.md). Block comments
 * (`/* ... *\/`) are not directive candidates: the repo has no block-comment exemptions, and
 * offset-within-comment matching was the root cause of prior fail-open gaps.
 */
export const exemptionDirectives = (sourceFile: ts.SourceFile, tag: string): readonly ExemptionDirective[] => {
  const directives: ExemptionDirective[] = [];
  for (const range of collectCommentRanges(sourceFile)) {
    if (range.kind !== ts.SyntaxKind.SingleLineCommentTrivia) continue;
    const commentStart = range.pos;
    const commentEnd = range.end;
    const body = sourceFile.text.slice(commentStart + 2, commentEnd);
    const directive = parseDirectiveInBody(body, tag);
    if (!directive) continue;
    directives.push({
      reason: directive.reason,
      start: commentStart + 2 + directive.tagOffset,
      commentStart,
      commentEnd,
    });
  }
  return directives.sort((a, b) => a.start - b.start);
};

// getTokenAtPosition is a TypeScript internal API without public type declarations.
const getTokenAtPosition = (
  ts as unknown as { getTokenAtPosition: (sourceFile: ts.SourceFile, position: number) => ts.Node }
).getTokenAtPosition;

export const issueAt = (sourceFile: ts.SourceFile, node: ts.Node, message: string): Issue => {
  const position = sourceFile.getLineAndCharacterOfPosition(node.getStart(sourceFile));
  return {
    file: normalize(path.relative(process.cwd(), sourceFile.fileName)),
    line: position.line + 1,
    column: position.character + 1,
    message,
  };
};

export const issueAtRoot = (rootDir: string, sourceFile: ts.SourceFile, node: ts.Node, message: string): Issue => {
  const position = sourceFile.getLineAndCharacterOfPosition(node.getStart(sourceFile));
  return {
    file: normalize(path.relative(rootDir, sourceFile.fileName)),
    line: position.line + 1,
    column: position.character + 1,
    message,
  };
};

export const issueAtPosition = (sourceFile: ts.SourceFile, position: number, message: string): Issue =>
  issueAt(sourceFile, getTokenAtPosition(sourceFile, position), message);

const exemptionAnchor = (node: ts.Node): ts.Node => {
  if (
    ts.isVariableDeclaration(node) &&
    ts.isVariableDeclarationList(node.parent) &&
    ts.isVariableStatement(node.parent.parent)
  ) {
    return node.parent.parent;
  }
  if (!ts.isParameter(node) && !ts.isPropertyAssignment(node)) return node;
  let current: ts.Node | undefined = node.parent;
  while (current) {
    if (
      ts.isVariableStatement(current) ||
      ts.isFunctionDeclaration(current) ||
      ts.isMethodDeclaration(current) ||
      ts.isMethodSignature(current) ||
      ts.isPropertyDeclaration(current) ||
      ts.isPropertySignature(current)
    ) {
      return current;
    }
    current = current.parent;
  }
  return node;
};

const exemptionAnchors = (node: ts.Node): ts.Node[] => {
  const primary = exemptionAnchor(node);
  if (ts.isPropertyAssignment(node)) return [node, primary];
  if (!ts.isPropertySignature(node) || !ts.isTypeLiteralNode(node.parent)) return [primary];
  const anchors = [primary];
  let current: ts.Node | undefined = node.parent.parent;
  while (current) {
    if (
      ts.isVariableStatement(current) ||
      ts.isFunctionDeclaration(current) ||
      ts.isMethodDeclaration(current) ||
      ts.isPropertyDeclaration(current) ||
      ts.isPropertySignature(current)
    ) {
      anchors.push(current);
    }
    current = current.parent;
  }
  return anchors;
};

const enclosingStatement = (node: ts.Node): ts.Node => {
  let current: ts.Node = node;
  while (!ts.isStatement(current) && current.parent) current = current.parent;
  return current;
};

export const exemptionFor = (
  sourceFile: ts.SourceFile,
  node: ts.Node,
  tag = "primitive-type-exempt",
): { reason: string; start: number; validPosition: boolean } | undefined => {
  const directives = exemptionDirectives(sourceFile, tag);
  const anchors = tag === "primitive-type-exempt" ? exemptionAnchors(node) : [enclosingStatement(node)];
  for (const anchor of anchors) {
    const comments = ts.getLeadingCommentRanges(sourceFile.text, anchor.getFullStart()) ?? [];
    const last = comments.at(-1);
    if (!last) continue;
    const directive = directives.find((candidate) => candidate.commentStart === last.pos);
    if (!directive) continue;
    const commentEnd = sourceFile.getLineAndCharacterOfPosition(last.end).line;
    const declarationStart = sourceFile.getLineAndCharacterOfPosition(anchor.getStart(sourceFile)).line;
    return {
      reason: directive.reason,
      start: directive.start,
      validPosition: declarationStart === commentEnd + 1,
    };
  }
  return undefined;
};
