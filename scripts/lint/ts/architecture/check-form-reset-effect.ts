import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";

const RULE_COMMENT_MARKER = "lint: form-reset-effect-exempt";
const TEST_FILE_SUFFIXES = [".test.ts", ".test.tsx", ".spec.ts", ".spec.tsx", ".stories.ts", ".stories.tsx"];

const toRepoRelative = (rootDir: string, filePath: string): string =>
  path.relative(rootDir, filePath).replaceAll(path.sep, "/");

const isUseFormCall = (node: ts.Expression | undefined): node is ts.CallExpression =>
  node !== undefined &&
  ts.isCallExpression(node) &&
  ((ts.isIdentifier(node.expression) && node.expression.text === "useForm") ||
    (ts.isPropertyAccessExpression(node.expression) && node.expression.name.text === "useForm"));

const isUseEffectCall = (node: ts.CallExpression): boolean =>
  (ts.isIdentifier(node.expression) && node.expression.text === "useEffect") ||
  (ts.isPropertyAccessExpression(node.expression) && node.expression.name.text === "useEffect");

const functionBody = (node: ts.Expression | undefined): ts.ConciseBody | undefined => {
  if (node && (ts.isArrowFunction(node) || ts.isFunctionExpression(node))) return node.body;
  return undefined;
};

const resetBindingName = (element: ts.BindingElement): string | null => {
  const propertyName = element.propertyName ?? element.name;
  return ts.isIdentifier(propertyName) && propertyName.text === "reset" && ts.isIdentifier(element.name)
    ? element.name.text
    : null;
};

const recordResetBindings = (pattern: ts.ObjectBindingPattern, resets: Set<string>): void => {
  for (const element of pattern.elements) {
    const name = resetBindingName(element);
    if (name) resets.add(name);
  }
};

const collectVariableDeclarations = (source: ts.SourceFile): ts.VariableDeclaration[] => {
  const declarations: ts.VariableDeclaration[] = [];
  const visit = (node: ts.Node): void => {
    if (ts.isVariableDeclaration(node)) declarations.push(node);
    ts.forEachChild(node, visit);
  };
  visit(source);
  return declarations;
};

const recordDirectUseFormBinding = (
  declaration: ts.VariableDeclaration,
  forms: Set<string>,
  resets: Set<string>,
): boolean => {
  if (!isUseFormCall(declaration.initializer)) return false;
  if (ts.isIdentifier(declaration.name)) forms.add(declaration.name.text);
  if (ts.isObjectBindingPattern(declaration.name)) recordResetBindings(declaration.name, resets);
  return true;
};

const recordAliasBinding = (declaration: ts.VariableDeclaration, forms: Set<string>, resets: Set<string>): void => {
  const { name, initializer } = declaration;
  if (!initializer || !ts.isIdentifier(initializer)) return;
  if (ts.isIdentifier(name)) {
    if (forms.has(initializer.text)) forms.add(name.text);
    if (resets.has(initializer.text)) resets.add(name.text);
  }
  if (ts.isObjectBindingPattern(name) && forms.has(initializer.text)) recordResetBindings(name, resets);
};

const findFormBindings = (source: ts.SourceFile): { forms: Set<string>; resets: Set<string> } => {
  const forms = new Set<string>();
  const resets = new Set<string>();
  for (const declaration of collectVariableDeclarations(source)) {
    if (!recordDirectUseFormBinding(declaration, forms, resets)) recordAliasBinding(declaration, forms, resets);
  }
  return { forms, resets };
};

const hasReasonedExemption = (source: ts.SourceFile, node: ts.Node): boolean => {
  const start = node.getStart(source);
  const line = source.getLineAndCharacterOfPosition(start).line;
  const previousStart = source.getPositionOfLineAndCharacter(Math.max(0, line - 3), 0);
  return source.text
    .slice(previousStart, start)
    .split("\n")
    .some((line) => hasReasonedComment(line));
};

const commentReason = (line: string): string | null => {
  const markerIndex = line.indexOf(RULE_COMMENT_MARKER);
  if (markerIndex < 0) return null;
  const beforeMarker = line.slice(0, markerIndex).trimStart();
  if (!beforeMarker.startsWith("//") && !beforeMarker.startsWith("*") && !beforeMarker.startsWith("/*")) return null;
  const reason = line.slice(markerIndex + RULE_COMMENT_MARKER.length).trim();
  return reason.startsWith("-") && reason.slice(1).trim().length > 0 ? reason.slice(1).trim() : "";
};

const hasReasonedComment = (line: string): boolean => (commentReason(line)?.length ?? 0) > 0;

const commentIssues = (rootDir: string, filePath: string, source: ts.SourceFile): Issue[] => {
  const issues: Issue[] = [];
  for (const [lineIndex, lineText] of source.text.split("\n").entries()) {
    const reason = commentReason(lineText);
    if (reason === null || reason.length > 0) continue;
    const line = lineIndex;
    const character = lineText.indexOf(RULE_COMMENT_MARKER);
    issues.push({
      file: toRepoRelative(rootDir, filePath),
      line: line + 1,
      column: character + 1,
      message: 'Form reset effect exemption requires "lint: form-reset-effect-exempt - <reason>".',
    });
  }
  return issues;
};

const resetCallsInEffect = (
  rootDir: string,
  filePath: string,
  source: ts.SourceFile,
  forms: ReadonlySet<string>,
  resets: ReadonlySet<string>,
): Issue[] => {
  const issues: Issue[] = [];
  const visitEffectBody = (node: ts.Node): void => {
    if (ts.isArrowFunction(node) || ts.isFunctionExpression(node) || ts.isFunctionDeclaration(node)) return;
    if (ts.isCallExpression(node)) {
      const expression = node.expression;
      const isReset =
        (ts.isIdentifier(expression) && resets.has(expression.text)) ||
        (ts.isPropertyAccessExpression(expression) &&
          expression.name.text === "reset" &&
          ts.isIdentifier(expression.expression) &&
          forms.has(expression.expression.text));
      if (isReset && !hasReasonedExemption(source, node)) {
        const { line, character } = source.getLineAndCharacterOfPosition(node.getStart(source));
        issues.push({
          file: toRepoRelative(rootDir, filePath),
          line: line + 1,
          column: character + 1,
          message: "Do not reset a useForm draft inside useEffect; use the shared form draft synchronization hook.",
        });
      }
    }
    ts.forEachChild(node, visitEffectBody);
  };
  const visit = (node: ts.Node): void => {
    if (ts.isCallExpression(node) && isUseEffectCall(node)) {
      const body = functionBody(node.arguments[0]);
      if (body) visitEffectBody(body);
    }
    ts.forEachChild(node, visit);
  };
  ts.forEachChild(source, visit);
  return issues;
};

const checkFile = (rootDir: string, filePath: string): Issue[] => {
  const normalized = filePath.replaceAll("\\", "/");
  if (TEST_FILE_SUFFIXES.some((suffix) => normalized.endsWith(suffix)) || normalized.endsWith(".gen.ts")) return [];
  const source = ts.createSourceFile(filePath, fs.readFileSync(filePath, "utf8"), ts.ScriptTarget.Latest, true);
  const bindings = findFormBindings(source);
  return [
    ...commentIssues(rootDir, filePath, source),
    ...resetCallsInEffect(rootDir, filePath, source, bindings.forms, bindings.resets),
  ];
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] =>
  collectRepositoryFiles([path.join(rootDir, "frontend", "src")], { extensions: [".ts", ".tsx"] }).flatMap((filePath) =>
    checkFile(rootDir, filePath),
  );

if (isCli(import.meta.url)) {
  void runCli(runCheck, "No form resets inside useEffect callbacks detected.");
}
