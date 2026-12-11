/** Shared parsing for reasoned lint exemptions in TypeScript comments. */

import ts from "@typescript/typescript6";

export type Exemption = Readonly<{ rule: string; reason: string }>;
export type CommentExemption = Readonly<{ start: number; end: number; exemption: Exemption | undefined }>;
export type TypeScriptCommentExemptionOptions = Readonly<{ includeBlockComments?: boolean }>;

const ruleCharacter = (character: string): boolean =>
  (character >= "a" && character <= "z") || (character >= "0" && character <= "9") || character === "-";

const parseCommentBody = (body: string): Exemption | undefined => {
  const separator = " - ";
  const index = body.indexOf(separator);
  if (index < 0) return undefined;
  const directive = body.slice(0, index);
  const reason = body.slice(index + separator.length).trim();
  const prefix = "lint: ";
  if (!directive.startsWith(prefix) || reason.length === 0) return undefined;
  const rule = directive.slice(prefix.length);
  if (rule.length === 0 || rule.startsWith("-") || rule.endsWith("-") || ![...rule].every(ruleCharacter)) {
    return undefined;
  }
  return { rule, reason };
};

const commentBody = (comment: string): string =>
  comment.startsWith("/*") && comment.endsWith("*/") ? comment.slice(2, -2).trim() : comment.slice(2).trim();

const parseComments = (comment: string): readonly (Exemption | undefined)[] => {
  const body = commentBody(comment);
  const parts = body.split(";").map((part) => part.trim());
  const lintParts = parts.filter((part) => part.startsWith("lint: "));
  if (lintParts.length === 0) return [undefined];
  return lintParts.map(parseCommentBody);
};

export const typescript_comment_exemptions = (
  source: string,
  options: TypeScriptCommentExemptionOptions = {},
): readonly CommentExemption[] => {
  const scanner = ts.createScanner(ts.ScriptTarget.Latest, false, ts.LanguageVariant.Standard, source);
  const comments: CommentExemption[] = [];
  for (let token = scanner.scan(); token !== ts.SyntaxKind.EndOfFileToken; token = scanner.scan()) {
    if (
      token === ts.SyntaxKind.SingleLineCommentTrivia ||
      (options.includeBlockComments === true && token === ts.SyntaxKind.MultiLineCommentTrivia)
    ) {
      for (const exemption of parseComments(scanner.getTokenText())) {
        comments.push({
          start: scanner.getTokenPos(),
          end: scanner.getTextPos(),
          exemption,
        });
      }
    }
  }
  return comments;
};

export const parse_typescript_exemption = (source: string): Exemption | undefined =>
  typescript_comment_exemptions(source).find((comment) => comment.exemption !== undefined)?.exemption;

export const has_typescript_exemption = (
  source: string,
  start: number,
  end: number,
  rule: string,
  options: TypeScriptCommentExemptionOptions = {},
): boolean =>
  typescript_comment_exemptions(source, options).some(
    (comment) => comment.start >= start && comment.end <= end && comment.exemption?.rule === rule,
  );

export const has_typescript_directive = (
  source: string,
  rule: string,
  options: TypeScriptCommentExemptionOptions = {},
): boolean =>
  typescript_comment_exemptions(source, options).some((comment) => {
    const raw = source.slice(comment.start, comment.end);
    return commentBody(raw)
      .split(";")
      .some((part) => part.trim().startsWith(`lint: ${rule}`));
  });

export const line_allows_rule = (exemption: Exemption | undefined, rule: string): boolean => exemption?.rule === rule;
