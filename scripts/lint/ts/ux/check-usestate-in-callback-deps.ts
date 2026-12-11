import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";

const IGNORE_COMMENT = "lint-ignore: usestate-in-callback-deps";

let currentRootDir = process.cwd();

const hasIgnoreComment = (sourceFile: ts.SourceFile, pos: number): boolean => {
  const { line } = sourceFile.getLineAndCharacterOfPosition(pos);
  const lineStart = sourceFile.getPositionOfLineAndCharacter(line, 0);
  const prevLineStart = line > 0 ? sourceFile.getPositionOfLineAndCharacter(line - 1, 0) : 0;
  const fullText = sourceFile.getFullText();
  const checkRange = fullText.slice(prevLineStart, lineStart + 200);
  return checkRange.includes(IGNORE_COMMENT);
};

const getCalleeName = (expr: ts.Expression): string => {
  if (ts.isIdentifier(expr)) return expr.text;
  if (ts.isPropertyAccessExpression(expr)) return expr.name.text;
  return "";
};

const tryExtractStateVar = (node: ts.Node): string | undefined => {
  if (!ts.isVariableDeclaration(node)) return undefined;
  if (!ts.isArrayBindingPattern(node.name)) return undefined;
  if (!node.initializer || !ts.isCallExpression(node.initializer)) return undefined;
  if (!["useState", "useReducer"].includes(getCalleeName(node.initializer.expression))) return undefined;
  const first = node.name.elements[0];
  if (first && ts.isBindingElement(first) && ts.isIdentifier(first.name)) return first.name.text;
  return undefined;
};

/** Collect names of useState/useReducer state variables in a function body. */
const collectStateVars = (body: ts.Node): Set<string> => {
  const stateVars = new Set<string>();
  const visit = (node: ts.Node) => {
    const name = tryExtractStateVar(node);
    if (name) stateVars.add(name);
    ts.forEachChild(node, visit);
  };
  ts.forEachChild(body, visit);
  return stateVars;
};

/** Extract identifier names from a dependency array literal. */
const depsArrayNames = (depsArg: ts.Expression): Set<string> => {
  const names = new Set<string>();
  if (!ts.isArrayLiteralExpression(depsArg)) return names;
  for (const el of depsArg.elements) {
    if (ts.isIdentifier(el)) names.add(el.text);
    // Handle property access like `preference.auto_title_generation_enabled`
    if (ts.isPropertyAccessExpression(el) && ts.isIdentifier(el.expression)) {
      names.add(el.expression.text);
    }
  }
  return names;
};

interface CallbackInfo {
  name: string;
  stateDepsInCallback: string[];
  pos: number;
}

const isFunctionBoundary = (node: ts.Node): boolean =>
  ts.isFunctionDeclaration(node) ||
  ts.isArrowFunction(node) ||
  ts.isFunctionExpression(node) ||
  ts.isMethodDeclaration(node);

const tryExtractCallbackInfo = (
  node: ts.Node,
  stateVars: Set<string>,
  sourceFile: ts.SourceFile,
): CallbackInfo | undefined => {
  if (!ts.isVariableDeclaration(node)) return undefined;
  if (!ts.isIdentifier(node.name)) return undefined;
  if (!node.initializer || !ts.isCallExpression(node.initializer)) return undefined;
  if (getCalleeName(node.initializer.expression) !== "useCallback") return undefined;
  const args = node.initializer.arguments;
  if (args.length < 2) return undefined;
  const stateDeps = [...depsArrayNames(args[1])].filter((d) => stateVars.has(d));
  if (stateDeps.length === 0) return undefined;
  if (hasIgnoreComment(sourceFile, node.initializer.getStart())) return undefined;
  return { name: node.name.text, stateDepsInCallback: stateDeps, pos: node.initializer.getStart() };
};

/**
 * Collect useCallback declarations that have useState values in their dep array.
 * Only looks at the immediate function scope (not nested).
 */
const collectCallbacksWithStateDeps = (
  body: ts.Node,
  stateVars: Set<string>,
  sourceFile: ts.SourceFile,
): CallbackInfo[] => {
  const results: CallbackInfo[] = [];
  const visit = (node: ts.Node) => {
    const info = tryExtractCallbackInfo(node, stateVars, sourceFile);
    if (info) results.push(info);
    if (!isFunctionBoundary(node)) ts.forEachChild(node, visit);
  };
  ts.forEachChild(body, visit);
  return results;
};

const extractEffectHits = (
  node: ts.CallExpression,
  callbackNames: Set<string>,
): Array<{ callbackName: string; pos: number }> => {
  if (getCalleeName(node.expression) !== "useEffect") return [];
  if (node.arguments.length < 2) return [];
  const deps = depsArrayNames(node.arguments[1]);
  return [...callbackNames].filter((cb) => deps.has(cb)).map((cb) => ({ callbackName: cb, pos: node.getStart() }));
};

/** Find useEffect calls whose dep array contains any of the given callback names. */
const findEffectsWithCallbackDeps = (
  body: ts.Node,
  callbackNames: Set<string>,
): Array<{ callbackName: string; pos: number }> => {
  const results: Array<{ callbackName: string; pos: number }> = [];
  const visit = (node: ts.Node) => {
    if (ts.isCallExpression(node)) results.push(...extractEffectHits(node, callbackNames));
    ts.forEachChild(node, visit);
  };
  ts.forEachChild(body, visit);
  return results;
};

/** Visit top-level function-like nodes (hooks are typically top-level functions). */
const visitFunctionBodies = (sourceFile: ts.SourceFile, visitor: (body: ts.Node) => void): void => {
  const visit = (node: ts.Node) => {
    if (ts.isFunctionDeclaration(node) || ts.isArrowFunction(node) || ts.isFunctionExpression(node)) {
      if (node.body) visitor(node.body);
      // Also descend so nested hooks in render functions are checked
      ts.forEachChild(node, visit);
    } else {
      ts.forEachChild(node, visit);
    }
  };
  ts.forEachChild(sourceFile, visit);
};

const checkFile = (filePath: string, issues: Issue[]): void => {
  const content = fs.readFileSync(filePath, "utf8");
  if (!content.includes("useEffect") || !content.includes("useState") || !content.includes("useCallback")) return;

  const sourceFile = ts.createSourceFile(filePath, content, ts.ScriptTarget.Latest, true);
  const relPath = path.relative(currentRootDir, filePath);

  visitFunctionBodies(sourceFile, (body) => {
    const stateVars = collectStateVars(body);
    if (stateVars.size === 0) return;

    const callbacks = collectCallbacksWithStateDeps(body, stateVars, sourceFile);
    if (callbacks.length === 0) return;

    const callbackNameMap = new Map(callbacks.map((c) => [c.name, c]));
    const hits = findEffectsWithCallbackDeps(body, new Set(callbackNameMap.keys()));

    for (const hit of hits) {
      const cb = callbackNameMap.get(hit.callbackName)!;
      const { line, character } = sourceFile.getLineAndCharacterOfPosition(hit.pos);
      issues.push({
        file: relPath,
        line: line + 1,
        column: character + 1,
        message:
          `useEffect depends on '${cb.name}', whose useCallback deps include useState values: [${cb.stateDepsInCallback.join(", ")}]. ` +
          "State changes rebuild the callback → useEffect re-fires → potential infinite loop. " +
          "Read the state via a ref inside the callback and remove it from useCallback deps. " +
          `To suppress: add \`// ${IGNORE_COMMENT}\` before the useCallback.`,
      });
    }
  });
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

const LIMITATIONS_WARNING = [
  "NOTE: This check has known blind spots:",
  "  - Cross-file chains: useCallback in hook A + useEffect in hook B (callback passed as prop) are NOT detected.",
  "  - Aliased callbacks: renaming before passing to useEffect is NOT detected.",
  "  - useReducer dispatch in deps is NOT detected.",
  "  Manual review is still needed for these patterns.",
].join("\n");

if (isCli(import.meta.url)) {
  console.warn(LIMITATIONS_WARNING);
  void runCli(runCheck, "No useState-in-callback-deps violations found.");
}
