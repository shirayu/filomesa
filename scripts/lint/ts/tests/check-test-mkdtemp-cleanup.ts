import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";

const TEST_FILE_SUFFIX = ".test.ts";

type TempDirCandidate = {
  name: string;
  pos: number;
};

const isCallNamed = (node: ts.CallExpression, names: ReadonlySet<string>): boolean =>
  ts.isPropertyAccessExpression(node.expression) && names.has(node.expression.name.text);

const isMkdtempCall = (node: ts.Node): node is ts.CallExpression =>
  ts.isCallExpression(node) && isCallNamed(node, new Set(["mkdtemp", "mkdtempSync"]));

const isRmCall = (node: ts.Node): node is ts.CallExpression =>
  ts.isCallExpression(node) && isCallNamed(node, new Set(["rm", "rmSync"]));

const unawait = (node: ts.Expression): ts.Expression => (ts.isAwaitExpression(node) ? node.expression : node);

const hasRecursiveCleanupOptions = (node: ts.CallExpression): boolean => {
  const options = node.arguments[1];
  if (!options || !ts.isObjectLiteralExpression(options)) return false;
  return options.properties.some(
    (property) =>
      ts.isPropertyAssignment(property) &&
      ts.isIdentifier(property.name) &&
      property.name.text === "recursive" &&
      property.initializer.kind === ts.SyntaxKind.TrueKeyword,
  );
};

const lineColumn = (sourceFile: ts.SourceFile, pos: number): { line: number; column: number } => {
  const { line, character } = sourceFile.getLineAndCharacterOfPosition(pos);
  return { line: line + 1, column: character + 1 };
};

const nearestNonCallParent = (node: ts.Node): ts.Node | undefined => {
  let current = node.parent;
  while (current && ts.isParenthesizedExpression(current)) current = current.parent;
  return current;
};

const isPathJoinArgument = (node: ts.CallExpression): boolean => {
  const parent = nearestNonCallParent(node);
  return (
    !!parent &&
    ts.isCallExpression(parent) &&
    ts.isPropertyAccessExpression(parent.expression) &&
    ts.isIdentifier(parent.expression.expression) &&
    parent.expression.expression.text === "path" &&
    parent.expression.name.text === "join"
  );
};

const collectTempDirCandidates = (sourceFile: ts.SourceFile, issues: Issue[], rootDir: string): TempDirCandidate[] => {
  const candidates: TempDirCandidate[] = [];

  const visit = (node: ts.Node) => {
    if (!isMkdtempCall(node)) {
      ts.forEachChild(node, visit);
      return;
    }

    if (isPathJoinArgument(node)) {
      const { line, column } = lineColumn(sourceFile, node.getStart(sourceFile));
      issues.push({
        file: path.relative(rootDir, sourceFile.fileName),
        line,
        column,
        message:
          "fs.mkdtemp result is used only as a parent path; store the temporary directory and remove it recursively in cleanup.",
      });
      return;
    }

    const parent = nearestNonCallParent(node);
    const initializer = parent && ts.isAwaitExpression(parent) ? parent : node;
    const assignmentParent = initializer.parent;
    const declaration = assignmentParent;
    if (
      declaration &&
      ts.isVariableDeclaration(declaration) &&
      ts.isIdentifier(declaration.name) &&
      declaration.initializer &&
      unawait(declaration.initializer) === node
    ) {
      candidates.push({ name: declaration.name.text, pos: node.getStart(sourceFile) });
      return;
    }

    if (
      assignmentParent &&
      ts.isBinaryExpression(assignmentParent) &&
      assignmentParent.operatorToken.kind === ts.SyntaxKind.EqualsToken &&
      ts.isIdentifier(assignmentParent.left) &&
      unawait(assignmentParent.right) === node
    ) {
      candidates.push({ name: assignmentParent.left.text, pos: node.getStart(sourceFile) });
      return;
    }

    const { line, column } = lineColumn(sourceFile, node.getStart(sourceFile));
    issues.push({
      file: path.relative(rootDir, sourceFile.fileName),
      line,
      column,
      message: "fs.mkdtemp result must be assigned to a named directory variable and removed recursively in cleanup.",
    });
  };

  ts.forEachChild(sourceFile, visit);
  return candidates;
};

const collectCleanupEvidence = (
  sourceFile: ts.SourceFile,
): {
  cleanedVariables: Set<string>;
  cleanedCollections: Set<string>;
  pushedCollectionsByVariable: Map<string, Set<string>>;
} => {
  const cleanedVariables = new Set<string>();
  const cleanedCollections = new Set<string>();
  const pushedCollectionsByVariable = new Map<string, Set<string>>();

  const rememberPush = (variable: string, collection: string): void => {
    const collections = pushedCollectionsByVariable.get(variable) ?? new Set<string>();
    collections.add(collection);
    pushedCollectionsByVariable.set(variable, collections);
  };

  const bodyCleansLoopVariable = (body: ts.Statement, loopVariable: string): boolean => {
    let found = false;
    const visit = (node: ts.Node) => {
      if (
        isRmCall(node) &&
        hasRecursiveCleanupOptions(node) &&
        ts.isIdentifier(node.arguments[0]) &&
        node.arguments[0].text === loopVariable
      ) {
        found = true;
      }
      if (!found) ts.forEachChild(node, visit);
    };
    visit(body);
    return found;
  };

  const collectionNameFromForOfExpression = (expression: ts.Expression): string | undefined => {
    if (ts.isIdentifier(expression)) return expression.text;
    if (
      ts.isCallExpression(expression) &&
      ts.isPropertyAccessExpression(expression.expression) &&
      expression.expression.name.text === "splice" &&
      ts.isIdentifier(expression.expression.expression)
    ) {
      return expression.expression.expression.text;
    }
    return undefined;
  };

  const visit = (node: ts.Node) => {
    if (isRmCall(node) && hasRecursiveCleanupOptions(node) && ts.isIdentifier(node.arguments[0])) {
      cleanedVariables.add(node.arguments[0].text);
    }

    if (
      ts.isCallExpression(node) &&
      ts.isPropertyAccessExpression(node.expression) &&
      node.expression.name.text === "push" &&
      ts.isIdentifier(node.expression.expression) &&
      node.arguments.length > 0 &&
      ts.isIdentifier(node.arguments[0])
    ) {
      rememberPush(node.arguments[0].text, node.expression.expression.text);
    }

    if (
      ts.isForOfStatement(node) &&
      ts.isVariableDeclarationList(node.initializer) &&
      node.initializer.declarations.length === 1
    ) {
      const declaration = node.initializer.declarations[0];
      const collectionName = collectionNameFromForOfExpression(node.expression);
      if (
        collectionName &&
        ts.isIdentifier(declaration.name) &&
        bodyCleansLoopVariable(node.statement, declaration.name.text)
      ) {
        cleanedCollections.add(collectionName);
      }
    }

    ts.forEachChild(node, visit);
  };

  ts.forEachChild(sourceFile, visit);
  return { cleanedVariables, cleanedCollections, pushedCollectionsByVariable };
};

const checkFile = (filePath: string, rootDir: string): Issue[] => {
  const content = fs.readFileSync(filePath, "utf8");
  const sourceFile = ts.createSourceFile(filePath, content, ts.ScriptTarget.Latest, true);
  const issues: Issue[] = [];
  const candidates = collectTempDirCandidates(sourceFile, issues, rootDir);
  const { cleanedVariables, cleanedCollections, pushedCollectionsByVariable } = collectCleanupEvidence(sourceFile);

  for (const candidate of candidates) {
    const pushedCollections = pushedCollectionsByVariable.get(candidate.name) ?? new Set<string>();
    const hasCollectionCleanup = [...pushedCollections].some((collection) => cleanedCollections.has(collection));
    if (cleanedVariables.has(candidate.name) || hasCollectionCleanup) continue;

    const { line, column } = lineColumn(sourceFile, candidate.pos);
    issues.push({
      file: path.relative(rootDir, filePath),
      line,
      column,
      message:
        "Temporary directory created with fs.mkdtemp must be removed with fs.rm/fs.rmSync and recursive: true cleanup.",
    });
  }

  return issues;
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] => {
  const scriptsDir = path.join(rootDir, "scripts");
  if (!fs.existsSync(scriptsDir)) return [];
  return collectRepositoryFiles([scriptsDir], { extensions: [TEST_FILE_SUFFIX] }).flatMap((f) => checkFile(f, rootDir));
};

if (isCli(import.meta.url)) {
  void runCli(runCheck, "All test fs.mkdtemp temporary directories are cleaned up recursively.");
}
