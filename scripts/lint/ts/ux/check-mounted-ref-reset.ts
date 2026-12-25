import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";
import { has_typescript_exemption } from "../../../packages/test_quality/exemption";

const EXEMPTION_RULE = "mounted-ref-reset-exempt";

let currentRootDir = process.cwd();

const isTestFile = (name: string): boolean => name.includes(".test.") || name.includes(".spec.");

const relativePath = (filePath: string): string => path.relative(currentRootDir, filePath).replaceAll(path.sep, "/");

const hasExemption = (sourceFile: ts.SourceFile, node: ts.Node): boolean => {
  const { line } = sourceFile.getLineAndCharacterOfPosition(node.getStart());
  const lineStart = sourceFile.getPositionOfLineAndCharacter(line, 0);
  const previousLineStart = line > 0 ? sourceFile.getPositionOfLineAndCharacter(line - 1, 0) : 0;
  return has_typescript_exemption(sourceFile.text, previousLineStart, lineStart + 200, EXEMPTION_RULE);
};

const issueAt = (filePath: string, sourceFile: ts.SourceFile, node: ts.Node, refName: string): Issue => {
  const { line, character } = sourceFile.getLineAndCharacterOfPosition(node.getStart());
  return {
    file: relativePath(filePath),
    line: line + 1,
    column: character + 1,
    message:
      `"${refName}" is set to false in a useEffect cleanup but is never reset to true elsewhere in this ` +
      "component/hook body. React StrictMode mounts, unmounts, and remounts each component once in " +
      "development; the cleanup runs on the simulated unmount, but nothing resets the ref back to true " +
      "on the remount, so it stays stuck at false for the component's entire real lifetime. Reset it at " +
      "the top of the same mount effect (or synchronously during render) instead of only inside the " +
      `cleanup. To suppress: add "// lint: ${EXEMPTION_RULE} - <reason>" on the preceding line.`,
  };
};

const isUseRefCall = (node: ts.Expression): boolean =>
  ts.isCallExpression(node) &&
  ((ts.isIdentifier(node.expression) && node.expression.text === "useRef") ||
    (ts.isPropertyAccessExpression(node.expression) &&
      ts.isIdentifier(node.expression.expression) &&
      node.expression.expression.text === "React" &&
      node.expression.name.text === "useRef"));

const isUseEffectCall = (node: ts.Expression): boolean =>
  ts.isCallExpression(node) &&
  ((ts.isIdentifier(node.expression) && node.expression.text === "useEffect") ||
    (ts.isPropertyAccessExpression(node.expression) &&
      ts.isIdentifier(node.expression.expression) &&
      node.expression.expression.text === "React" &&
      node.expression.name.text === "useEffect"));

const isFunctionBoundary = (node: ts.Node): node is ts.ArrowFunction | ts.FunctionExpression | ts.FunctionDeclaration =>
  ts.isArrowFunction(node) || ts.isFunctionExpression(node) || ts.isFunctionDeclaration(node);

/** Collect `const x = useRef(...)` names declared directly in a function body (not nested functions). */
const collectRefNames = (body: ts.Node): Set<string> => {
  const names = new Set<string>();
  const visit = (node: ts.Node) => {
    if (
      ts.isVariableDeclaration(node) &&
      ts.isIdentifier(node.name) &&
      node.initializer &&
      isUseRefCall(node.initializer)
    ) {
      names.add(node.name.text);
    }
    if (!isFunctionBoundary(node)) ts.forEachChild(node, visit);
  };
  ts.forEachChild(body, visit);
  return names;
};

/** Return true if `node` is an assignment `<refName>.current = <value>`, and matches the boolean literal. */
const isRefCurrentAssignment = (node: ts.Node, refName: string, value: boolean): boolean => {
  if (!ts.isBinaryExpression(node) || node.operatorToken.kind !== ts.SyntaxKind.EqualsToken) return false;
  const target = node.left;
  if (
    !ts.isPropertyAccessExpression(target) ||
    !ts.isIdentifier(target.expression) ||
    target.expression.text !== refName ||
    target.name.text !== "current"
  ) {
    return false;
  }
  return node.right.kind === (value ? ts.SyntaxKind.TrueKeyword : ts.SyntaxKind.FalseKeyword);
};

const containsAssignment = (node: ts.Node, refName: string, value: boolean): boolean => {
  let found = false;
  const visit = (child: ts.Node) => {
    if (found) return;
    if (isRefCurrentAssignment(child, refName, value)) {
      found = true;
      return;
    }
    ts.forEachChild(child, visit);
  };
  ts.forEachChild(node, visit);
  return found;
};

const getEffectCallback = (node: ts.CallExpression): ts.ArrowFunction | ts.FunctionExpression | undefined => {
  const callbackArg = node.arguments[0];
  if (!callbackArg) return undefined;
  if (!(ts.isArrowFunction(callbackArg) || ts.isFunctionExpression(callbackArg))) return undefined;
  if (!callbackArg.body || !ts.isBlock(callbackArg.body)) return undefined;
  return callbackArg;
};

const getCleanupFunction = (effectBody: ts.Block): ts.ArrowFunction | ts.FunctionExpression | undefined => {
  for (const stmt of effectBody.statements) {
    if (ts.isReturnStatement(stmt) && stmt.expression) {
      const expr = stmt.expression;
      if ((ts.isArrowFunction(expr) || ts.isFunctionExpression(expr)) && expr.body) {
        return expr;
      }
    }
  }
  return undefined;
};

/** Find every `useEffect(...)` call reachable in `body` without crossing a nested function boundary. */
const collectUseEffectCalls = (body: ts.Node): ts.CallExpression[] => {
  const calls: ts.CallExpression[] = [];
  const visit = (node: ts.Node) => {
    if (ts.isCallExpression(node) && isUseEffectCall(node)) {
      calls.push(node);
    }
    if (!isFunctionBoundary(node)) ts.forEachChild(node, visit);
  };
  ts.forEachChild(body, visit);
  return calls;
};

/** Find the first useEffect whose cleanup sets `refName.current = false`. */
const findCleanupSettingFalse = (effectCalls: ts.CallExpression[], refName: string): ts.CallExpression | undefined => {
  for (const effectCall of effectCalls) {
    const callback = getEffectCallback(effectCall);
    if (!callback || !ts.isBlock(callback.body)) continue;
    const cleanup = getCleanupFunction(callback.body);
    if (cleanup && ts.isBlock(cleanup.body) && containsAssignment(cleanup.body, refName, false)) {
      return effectCall;
    }
  }
  return undefined;
};

/** True if any effect's mount portion (outside its cleanup) resets `refName.current = true`. */
const hasMountEffectReset = (effectCalls: ts.CallExpression[], refName: string): boolean =>
  effectCalls.some((effectCall) => {
    const callback = getEffectCallback(effectCall);
    if (!callback || !ts.isBlock(callback.body)) return false;
    const mountStatements = callback.body.statements.filter((stmt) => !ts.isReturnStatement(stmt));
    return mountStatements.some((stmt) => containsAssignment(stmt, refName, true));
  });

/**
 * True if `refName.current = true` appears anywhere else in the component/hook
 * body: a render-time reset, or a reset from a nested callback (event handler,
 * useCallback, etc.) that the owner uses to recycle the same flag for an
 * unrelated "pending" state rather than mount tracking. Crossing function
 * boundaries here is deliberate so those legitimate patterns aren't flagged.
 */
const hasResetElsewhere = (body: ts.Node, refName: string): boolean => {
  let found = false;
  const visit = (node: ts.Node) => {
    if (found) return;
    if (ts.isCallExpression(node) && isUseEffectCall(node)) return;
    if (isRefCurrentAssignment(node, refName, true)) {
      found = true;
      return;
    }
    ts.forEachChild(node, visit);
  };
  ts.forEachChild(body, visit);
  return found;
};

const checkRefUsage = (
  refName: string,
  body: ts.Node,
  effectCalls: ts.CallExpression[],
  sourceFile: ts.SourceFile,
  filePath: string,
  issues: Issue[],
  seen: Set<ts.Node>,
): void => {
  const cleanupSetsFalse = findCleanupSettingFalse(effectCalls, refName);
  if (!cleanupSetsFalse || seen.has(cleanupSetsFalse)) return;

  const resetsTrueAnywhere = hasMountEffectReset(effectCalls, refName) || hasResetElsewhere(body, refName);
  if (resetsTrueAnywhere) return;

  seen.add(cleanupSetsFalse);
  if (!hasExemption(sourceFile, cleanupSetsFalse)) {
    issues.push(issueAt(filePath, sourceFile, cleanupSetsFalse, refName));
  }
};

const checkFunctionBody = (
  body: ts.Node,
  sourceFile: ts.SourceFile,
  filePath: string,
  issues: Issue[],
  seen: Set<ts.Node>,
): void => {
  const refNames = collectRefNames(body);
  if (refNames.size === 0) return;

  const effectCalls = collectUseEffectCalls(body);
  for (const refName of refNames) {
    checkRefUsage(refName, body, effectCalls, sourceFile, filePath, issues, seen);
  }
};

const checkFile = (filePath: string, issues: Issue[]): void => {
  const sourceFile = ts.createSourceFile(filePath, fs.readFileSync(filePath, "utf8"), ts.ScriptTarget.Latest, true);
  const seen = new Set<ts.Node>();

  const visit = (node: ts.Node) => {
    if (isFunctionBoundary(node) && node.body && ts.isBlock(node.body)) {
      checkFunctionBody(node.body, sourceFile, filePath, issues, seen);
    }
    ts.forEachChild(node, visit);
  };

  visit(sourceFile);
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] => {
  currentRootDir = rootDir;
  const targetDir = path.join(rootDir, "frontend", "src");
  const issues: Issue[] = [];
  for (const file of collectRepositoryFiles([targetDir], {
    extensions: [".ts", ".tsx"],
    includeFile: (filePath) => !isTestFile(path.basename(filePath)),
  })) {
    checkFile(file, issues);
  }
  return issues;
};

if (isCli(import.meta.url)) {
  void runCli(() => runCheck(), "Mounted-ref reset usage passed.");
}
