import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";

const IGNORE_COMMENT = "lint-ignore: async-useeffect-cleanup";

let currentRootDir = process.cwd();

const hasIgnoreComment = (sourceFile: ts.SourceFile, pos: number): boolean => {
  const { line } = sourceFile.getLineAndCharacterOfPosition(pos);
  const lineStart = sourceFile.getPositionOfLineAndCharacter(line, 0);
  const prevLineStart = line > 0 ? sourceFile.getPositionOfLineAndCharacter(line - 1, 0) : 0;
  const fullText = sourceFile.getFullText();
  const checkRange = fullText.slice(prevLineStart, lineStart + 200);
  return checkRange.includes(IGNORE_COMMENT);
};

/** Return true if the node is `useEffect(...)` call. */
const isUseEffectCall = (node: ts.CallExpression): boolean => {
  const expr = node.expression;
  if (ts.isIdentifier(expr) && expr.text === "useEffect") return true;
  // React.useEffect(...)
  if (
    ts.isPropertyAccessExpression(expr) &&
    ts.isIdentifier(expr.expression) &&
    expr.expression.text === "React" &&
    expr.name.text === "useEffect"
  )
    return true;
  return false;
};

/**
 * Return true if the deps array argument is present and non-empty.
 * Patterns:
 *   useEffect(fn)          → no deps arg  → skip (runs every render, different issue)
 *   useEffect(fn, [])      → empty array  → skip (fires once, no race)
 *   useEffect(fn, [a, b])  → non-empty    → flag
 */
const hasNonEmptyDepsArray = (node: ts.CallExpression): boolean => {
  const depsArg = node.arguments[1];
  if (!depsArg) return false;
  if (!ts.isArrayLiteralExpression(depsArg)) return false;
  return depsArg.elements.length > 0;
};

const isAsyncFunctionLike = (node: ts.Node): node is ts.ArrowFunction | ts.FunctionExpression =>
  (ts.isArrowFunction(node) || ts.isFunctionExpression(node)) &&
  (node.modifiers?.some((m) => m.kind === ts.SyntaxKind.AsyncKeyword) ?? false);

const isFunctionBoundary = (node: ts.Node): boolean =>
  ts.isArrowFunction(node) || ts.isFunctionExpression(node) || ts.isFunctionDeclaration(node);

/** Visit direct children of `body`, stopping at nested function boundaries. */
const visitShallow = (body: ts.Node, visitor: (node: ts.Node) => void): void => {
  const walk = (node: ts.Node) => {
    visitor(node);
    if (!isFunctionBoundary(node)) ts.forEachChild(node, walk);
  };
  ts.forEachChild(body, walk);
};

/**
 * Collect names of all async functions declared directly inside a function body.
 * Covers:
 *   const foo = async () => { ... }
 *   async function foo() { ... }
 */
const collectInnerAsyncFunctionNames = (body: ts.Node): Set<string> => {
  const names = new Set<string>();

  visitShallow(body, (node) => {
    if (ts.isVariableDeclaration(node) && node.initializer && isAsyncFunctionLike(node.initializer)) {
      if (ts.isIdentifier(node.name)) names.add(node.name.text);
    }
    if (
      ts.isFunctionDeclaration(node) &&
      node.name &&
      node.modifiers?.some((m) => m.kind === ts.SyntaxKind.AsyncKeyword)
    ) {
      names.add(node.name.text);
    }
  });

  return names;
};

/**
 * Return true if `node` (the async function body) contains a `setState`-style call:
 * an identifier starting with "set" followed by an uppercase letter.
 */
const containsSetStateCall = (body: ts.Node): boolean => {
  let found = false;

  const visit = (node: ts.Node) => {
    if (found) return;
    // regex: justified - parses repository source for repository analysis or contract tooling
    if (ts.isCallExpression(node) && ts.isIdentifier(node.expression) && /^set[A-Z]/.test(node.expression.text)) {
      found = true;
      return;
    }
    ts.forEachChild(node, visit);
  };

  ts.forEachChild(body, visit);
  return found;
};

const collectAsyncFunctionBodies = (effectBody: ts.Node, asyncFnNames: Set<string>): ts.Node[] => {
  const bodies: ts.Node[] = [];

  visitShallow(effectBody, (node) => {
    if (ts.isVariableDeclaration(node) && node.initializer && ts.isIdentifier(node.name)) {
      if (asyncFnNames.has(node.name.text) && isAsyncFunctionLike(node.initializer) && node.initializer.body) {
        bodies.push(node.initializer.body);
      }
    }
    if (ts.isFunctionDeclaration(node) && node.name && asyncFnNames.has(node.name.text) && node.body) {
      bodies.push(node.body);
    }
  });

  return bodies;
};

/** Return true if any named async function in `effectBody` calls setState. */
const innerAsyncCallsSetState = (effectBody: ts.Node, asyncFnNames: Set<string>): boolean => {
  if (asyncFnNames.size === 0) return false;
  return collectAsyncFunctionBodies(effectBody, asyncFnNames).some(containsSetStateCall);
};

/**
 * Return true if the effect callback returns a cleanup function.
 * Covers:
 *   return () => { ... }
 *   return cleanup;   ← identifier
 */
const returnsCleanup = (body: ts.Block): boolean => {
  for (const stmt of body.statements) {
    if (ts.isReturnStatement(stmt) && stmt.expression) {
      const expr = stmt.expression;
      if (ts.isArrowFunction(expr) || ts.isFunctionExpression(expr) || ts.isIdentifier(expr)) {
        return true;
      }
    }
  }
  return false;
};

const getEffectBody = (node: ts.CallExpression): ts.Block | undefined => {
  const callbackArg = node.arguments[0];
  if (!callbackArg) return undefined;
  if (!(ts.isArrowFunction(callbackArg) || ts.isFunctionExpression(callbackArg))) return undefined;
  if (!callbackArg.body || !ts.isBlock(callbackArg.body)) return undefined;
  return callbackArg.body;
};

const isViolation = (node: ts.CallExpression, sourceFile: ts.SourceFile): boolean => {
  if (!hasNonEmptyDepsArray(node)) return false;
  const effectBody = getEffectBody(node);
  if (!effectBody) return false;
  if (returnsCleanup(effectBody)) return false;
  const asyncFnNames = collectInnerAsyncFunctionNames(effectBody);
  if (!innerAsyncCallsSetState(effectBody, asyncFnNames)) return false;
  if (hasIgnoreComment(sourceFile, node.getStart())) return false;
  return true;
};

const checkFile = (filePath: string, issues: Issue[]): void => {
  const content = fs.readFileSync(filePath, "utf8");
  const sourceFile = ts.createSourceFile(filePath, content, ts.ScriptTarget.Latest, true);

  const visit = (node: ts.Node) => {
    if (ts.isCallExpression(node) && isUseEffectCall(node) && isViolation(node, sourceFile)) {
      const { line, character } = sourceFile.getLineAndCharacterOfPosition(node.getStart());
      issues.push({
        file: path.relative(currentRootDir, filePath),
        line: line + 1,
        column: character + 1,
        message:
          "useEffect with non-empty deps defines an async function that calls setState without a cleanup. " +
          "Add a cancellation flag (let cancelled = false) and return a cleanup that sets it to true, " +
          "then guard each setState call with `if (!cancelled)`. " +
          "To suppress: add `// lint-ignore: async-useeffect-cleanup` on the preceding line.",
      });
    }
    ts.forEachChild(node, visit);
  };

  ts.forEachChild(sourceFile, visit);
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] => {
  currentRootDir = rootDir;
  const issues: Issue[] = [];
  const targetDir = path.join(rootDir, "frontend", "src");

  for (const file of collectRepositoryFiles([targetDir], { extensions: [".ts", ".tsx"] })) {
    checkFile(file, issues);
  }

  return issues;
};

if (isCli(import.meta.url)) {
  void runCli(runCheck, "No unguarded async useEffect detected.");
}
