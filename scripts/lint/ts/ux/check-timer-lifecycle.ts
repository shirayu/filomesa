import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";
import { has_typescript_exemption } from "../../../packages/test_quality/exemption";

const EXEMPTION_RULE = "timer-lifecycle-exempt";
const TIMER_FUNCTIONS = new Set(["setTimeout", "setInterval"]);
const TIMER_GLOBALS = new Set(["window", "globalThis"]);
const EFFECT_HOOKS = new Set(["useEffect", "useLayoutEffect", "useInsertionEffect"]);

let currentRootDir = process.cwd();

const isTestFile = (name: string): boolean =>
  name.includes(".test.") || name.includes(".spec.") || name.includes(".testUtils.");

// Component files (.tsx) and hook files (use*.ts) own React lifecycles. Plain
// modules such as services and promise helpers have no component to outlive.
const isLifecycleOwnerFile = (name: string): boolean => name.endsWith(".tsx") || name.startsWith("use");

const relativePath = (filePath: string): string => path.relative(currentRootDir, filePath).replaceAll(path.sep, "/");

// The shared exemption scanner misreads comments that follow a template
// literal with substitutions, so each line is scanned in isolation.
const hasExemption = (sourceFile: ts.SourceFile, node: ts.Node): boolean => {
  const { line } = sourceFile.getLineAndCharacterOfPosition(node.getStart());
  const lines = sourceFile.text.split("\n");
  return [lines[line - 1], lines[line]].some(
    (text) => text !== undefined && has_typescript_exemption(text, 0, text.length, EXEMPTION_RULE),
  );
};

const timerName = (call: ts.CallExpression): string | undefined => {
  const callee = call.expression;
  if (ts.isIdentifier(callee) && TIMER_FUNCTIONS.has(callee.text)) return callee.text;
  if (
    ts.isPropertyAccessExpression(callee) &&
    ts.isIdentifier(callee.expression) &&
    TIMER_GLOBALS.has(callee.expression.text) &&
    TIMER_FUNCTIONS.has(callee.name.text)
  ) {
    return callee.name.text;
  }
  return undefined;
};

const isEffectHookCall = (node: ts.CallExpression): boolean => {
  const callee = node.expression;
  if (ts.isIdentifier(callee)) return EFFECT_HOOKS.has(callee.text);
  return (
    ts.isPropertyAccessExpression(callee) &&
    ts.isIdentifier(callee.expression) &&
    callee.expression.text === "React" &&
    EFFECT_HOOKS.has(callee.name.text)
  );
};

const issueAt = (filePath: string, sourceFile: ts.SourceFile, node: ts.Node, name: string): Issue => {
  const { line, character } = sourceFile.getLineAndCharacterOfPosition(node.getStart());
  return {
    file: relativePath(filePath),
    line: line + 1,
    column: character + 1,
    message:
      `${name}() is called outside an effect in a component/hook file, so nothing ties it to the owner's ` +
      "lifetime and it can fire after unmount. Use useTimeoutScheduler from @/hooks/useTimeoutScheduler, " +
      `or create the timer inside the effect that clears it. To suppress: add "// lint: ${EXEMPTION_RULE} - <reason>" ` +
      "on the preceding line.",
  };
};

const checkFile = (filePath: string, issues: Issue[]): void => {
  const sourceFile = ts.createSourceFile(filePath, fs.readFileSync(filePath, "utf8"), ts.ScriptTarget.Latest, true);

  const visit = (node: ts.Node, insideEffect: boolean) => {
    if (ts.isCallExpression(node)) {
      const name = timerName(node);
      if (name && !insideEffect && !hasExemption(sourceFile, node)) {
        issues.push(issueAt(filePath, sourceFile, node, name));
      }
      if (isEffectHookCall(node)) {
        ts.forEachChild(node, (child) => visit(child, true));
        return;
      }
    }
    ts.forEachChild(node, (child) => visit(child, insideEffect));
  };

  visit(sourceFile, false);
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] => {
  currentRootDir = rootDir;
  const targetDir = path.join(rootDir, "frontend", "src");
  const issues: Issue[] = [];
  for (const file of collectRepositoryFiles([targetDir], {
    extensions: [".ts", ".tsx"],
    includeFile: (filePath) => {
      const name = path.basename(filePath);
      return !isTestFile(name) && isLifecycleOwnerFile(name);
    },
  })) {
    checkFile(file, issues);
  }
  return issues;
};

if (isCli(import.meta.url)) {
  runCli(() => runCheck(), "Timer lifecycle usage passed.");
}
