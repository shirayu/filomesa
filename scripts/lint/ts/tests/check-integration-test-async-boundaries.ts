import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";

const TARGET_SUFFIXES = [".integration.test.ts", ".integration.test.tsx"];

const isPropertyAccessNamed = (node: ts.Node, name: string): node is ts.PropertyAccessExpression =>
  ts.isPropertyAccessExpression(node) && node.name.text === name;

const isScreenGetByRoleCall = (node: ts.Node): boolean => {
  if (!ts.isCallExpression(node)) return false;
  const expression = node.expression;
  return (
    isPropertyAccessNamed(expression, "getByRole") &&
    ts.isIdentifier(expression.expression) &&
    expression.expression.text === "screen"
  );
};

const isClickCallWithSynchronousScreenRoleQuery = (node: ts.Node): node is ts.CallExpression =>
  ts.isCallExpression(node) &&
  isPropertyAccessNamed(node.expression, "click") &&
  node.arguments.length > 0 &&
  isScreenGetByRoleCall(node.arguments[0]);

const isCallNamed = (node: ts.Node, name: string): node is ts.CallExpression =>
  ts.isCallExpression(node) &&
  ((ts.isIdentifier(node.expression) && node.expression.text === name) || isPropertyAccessNamed(node.expression, name));

const isAuthRecoveryServiceModuleSpecifier = (node: ts.Node): boolean =>
  ts.isStringLiteral(node) && node.text === "@/hooks/auth/authRecoveryService";

const importsAuthRecoveryService = (node: ts.Node): boolean =>
  ts.isImportDeclaration(node) && isAuthRecoveryServiceModuleSpecifier(node.moduleSpecifier);

const mocksAuthRecoveryService = (node: ts.Node): boolean =>
  ts.isCallExpression(node) &&
  isPropertyAccessNamed(node.expression, "mock") &&
  ts.isIdentifier(node.expression.expression) &&
  node.expression.expression.text === "vi" &&
  node.arguments.length > 0 &&
  isAuthRecoveryServiceModuleSpecifier(node.arguments[0]);

const isAuthServiceLoginExpression = (node: ts.Node): boolean =>
  isPropertyAccessNamed(node, "login") && ts.isIdentifier(node.expression) && node.expression.text === "authService";

const isExpectAuthServiceLoginCall = (node: ts.Node): boolean =>
  ts.isCallExpression(node) &&
  ts.isIdentifier(node.expression) &&
  node.expression.text === "expect" &&
  node.arguments.length === 1 &&
  isAuthServiceLoginExpression(node.arguments[0]);

const isAuthServiceLoginMockAssertion = (node: ts.Node): boolean => {
  if (!ts.isCallExpression(node)) return false;
  const expression = node.expression;
  return (
    isPropertyAccessNamed(expression, "toHaveBeenCalledWith") && isExpectAuthServiceLoginCall(expression.expression)
  );
};

const isInsideCallNamed = (node: ts.Node, name: string): boolean => {
  let current: ts.Node | undefined = node.parent;
  while (current) {
    if (isCallNamed(current, name)) {
      return true;
    }
    current = current.parent;
  }
  return false;
};

const checkFile = (rootDir: string, filePath: string): Issue[] => {
  const content = fs.readFileSync(filePath, "utf8");
  const sourceFile = ts.createSourceFile(filePath, content, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
  const issues: Issue[] = [];
  let hasAuthRecoveryServiceImport = false;
  let hasAuthRecoveryServiceMock = false;

  const visit = (node: ts.Node): void => {
    if (importsAuthRecoveryService(node)) {
      hasAuthRecoveryServiceImport = true;
    }

    if (mocksAuthRecoveryService(node)) {
      hasAuthRecoveryServiceMock = true;
    }

    if (isClickCallWithSynchronousScreenRoleQuery(node)) {
      const { line, character } = sourceFile.getLineAndCharacterOfPosition(node.getStart(sourceFile));
      issues.push({
        file: path.relative(rootDir, filePath),
        line: line + 1,
        column: character + 1,
        message:
          "Integration tests must not click screen.getByRole(...) directly. Use await screen.findByRole(...) for asynchronously rendered controls, or query within an already awaited container.",
      });
    }

    if (isAuthServiceLoginMockAssertion(node) && !isInsideCallNamed(node, "waitFor")) {
      const { line, character } = sourceFile.getLineAndCharacterOfPosition(node.getStart(sourceFile));
      issues.push({
        file: path.relative(rootDir, filePath),
        line: line + 1,
        column: character + 1,
        message:
          "Integration tests must wait for authService.login mock assertions with waitFor(...). Overlay login submit reaches the React Query mutation asynchronously.",
      });
    }

    ts.forEachChild(node, visit);
  };

  ts.forEachChild(sourceFile, visit);
  if (hasAuthRecoveryServiceImport && !hasAuthRecoveryServiceMock) {
    issues.push({
      file: path.relative(rootDir, filePath),
      line: 1,
      column: 1,
      message:
        "Integration tests that import authRecoveryService must mock '@/hooks/auth/authRecoveryService' in the same file, e.g. by returning a file-local createAuthRecoveryService() instance. The shared singleton couples the test to process-local auth-required marker state.",
    });
  }
  return issues;
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] => {
  const targetDir = path.join(rootDir, "frontend", "src");
  return collectRepositoryFiles([targetDir], {
    includeFile: (filePath) => TARGET_SUFFIXES.some((suffix) => filePath.endsWith(suffix)),
  }).flatMap((filePath) => checkFile(rootDir, filePath));
};

if (isCli(import.meta.url)) {
  void runCli(runCheck, "Integration test async boundaries are stable.");
}
