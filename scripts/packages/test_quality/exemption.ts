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

// The scanner has no parser context, so the caller must tell it where a template
// substitution ends and where a `/` starts a regex literal. Without that, the rest
// of the file is tokenized from the wrong state and later comments are lost.
const TOKENS_BEFORE_DIVISION: ReadonlySet<ts.SyntaxKind> = new Set([
  ts.SyntaxKind.Identifier,
  ts.SyntaxKind.PrivateIdentifier,
  ts.SyntaxKind.NumericLiteral,
  ts.SyntaxKind.BigIntLiteral,
  ts.SyntaxKind.StringLiteral,
  ts.SyntaxKind.RegularExpressionLiteral,
  ts.SyntaxKind.NoSubstitutionTemplateLiteral,
  ts.SyntaxKind.TemplateTail,
  ts.SyntaxKind.CloseParenToken,
  ts.SyntaxKind.CloseBracketToken,
  ts.SyntaxKind.CloseBraceToken,
  ts.SyntaxKind.PlusPlusToken,
  ts.SyntaxKind.MinusMinusToken,
  ts.SyntaxKind.ThisKeyword,
  ts.SyntaxKind.SuperKeyword,
  ts.SyntaxKind.TrueKeyword,
  ts.SyntaxKind.FalseKeyword,
  ts.SyntaxKind.NullKeyword,
  // `</div>`: the slash closes a JSX tag, it never starts a regex literal.
  ts.SyntaxKind.LessThanToken,
]);

type ScanContext = {
  // One entry per open template substitution: the count of unclosed `{` inside it.
  substitutionBraces: number[];
  previous: ts.SyntaxKind | undefined;
};

const isComment = (token: ts.SyntaxKind, options: TypeScriptCommentExemptionOptions): boolean =>
  token === ts.SyntaxKind.SingleLineCommentTrivia ||
  (options.includeBlockComments === true && token === ts.SyntaxKind.MultiLineCommentTrivia);

const isTrivia = (token: ts.SyntaxKind): boolean =>
  token === ts.SyntaxKind.WhitespaceTrivia || token === ts.SyntaxKind.NewLineTrivia;

const rescanCloseBrace = (scanner: ts.Scanner, context: ScanContext): ts.SyntaxKind => {
  const depth = context.substitutionBraces.length - 1;
  if (context.substitutionBraces[depth] > 0) {
    context.substitutionBraces[depth] -= 1;
    return ts.SyntaxKind.CloseBraceToken;
  }
  const token = scanner.reScanTemplateToken(false);
  if (token === ts.SyntaxKind.TemplateTail) context.substitutionBraces.pop();
  return token;
};

const resolveToken = (scanner: ts.Scanner, token: ts.SyntaxKind, context: ScanContext): ts.SyntaxKind => {
  const inSubstitution = context.substitutionBraces.length > 0;
  if (token === ts.SyntaxKind.TemplateHead) {
    context.substitutionBraces.push(0);
  } else if (token === ts.SyntaxKind.OpenBraceToken && inSubstitution) {
    context.substitutionBraces[context.substitutionBraces.length - 1] += 1;
  } else if (token === ts.SyntaxKind.CloseBraceToken && inSubstitution) {
    return rescanCloseBrace(scanner, context);
  } else if (
    (token === ts.SyntaxKind.SlashToken || token === ts.SyntaxKind.SlashEqualsToken) &&
    (context.previous === undefined || !TOKENS_BEFORE_DIVISION.has(context.previous))
  ) {
    return scanner.reScanSlashToken();
  }
  return token;
};

export const typescript_comment_exemptions = (
  source: string,
  options: TypeScriptCommentExemptionOptions = {},
): readonly CommentExemption[] => {
  const scanner = ts.createScanner(ts.ScriptTarget.Latest, false, ts.LanguageVariant.Standard, source);
  const comments: CommentExemption[] = [];
  const context: ScanContext = { substitutionBraces: [], previous: undefined };
  for (let token = scanner.scan(); token !== ts.SyntaxKind.EndOfFileToken; token = scanner.scan()) {
    if (isComment(token, options)) {
      for (const exemption of parseComments(scanner.getTokenText())) {
        comments.push({ start: scanner.getTokenPos(), end: scanner.getTextPos(), exemption });
      }
    } else if (!isTrivia(token)) {
      context.previous = resolveToken(scanner, token, context);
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
