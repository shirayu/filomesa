import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";

// regex: justified - parses repository source for repository analysis or contract tooling
const TEST_FILE_PATTERN = /\.(?:test|spec|stories)\.tsx?$/;
const NOTIFICATIONS_DIR = "frontend/src/features/notifications";
const FORBIDDEN_MODULE = "@/hooks/useUserSetting";
const FORBIDDEN_SYMBOL = "useUserSetting";
// regex: justified - parses repository source for repository analysis or contract tooling
const RULE_COMMENT_PATTERN = /lint:\s*(notification-preference-exempt)(?:\s*-\s*([^\n*}]+))?/g;
const CANDIDATE_EXTENSIONS = [".tsx", ".ts"];

type NamedImport = { localName: string; importedName: string; moduleSpecifier: string };

const toRepoRelative = (rootDir: string, filePath: string): string =>
  path.relative(rootDir, filePath).replaceAll(path.sep, "/");

const shouldSkip = (filePath: string): boolean => TEST_FILE_PATTERN.test(filePath.replaceAll("\\", "/"));

const hasReasonedExemption = (source: ts.SourceFile): boolean => {
  for (const match of source.text.matchAll(RULE_COMMENT_PATTERN)) {
    if ((match[2]?.trim().length ?? 0) > 0) return true;
  }
  return false;
};

// Resolves an import specifier to an absolute source file path, if it points inside frontend/src.
// Only follows same-project modules (relative paths and the "@/" alias); node_modules/type-only
// packages are not local dependency edges we need to walk.
const resolveModule = (rootDir: string, fromFile: string, specifier: string): string | null => {
  let base: string;
  if (specifier.startsWith(".")) {
    base = path.resolve(path.dirname(fromFile), specifier);
  } else if (specifier.startsWith("@/")) {
    base = path.join(rootDir, "frontend", "src", specifier.slice(2));
  } else {
    return null;
  }

  for (const ext of CANDIDATE_EXTENSIONS) {
    if (fs.existsSync(base + ext)) return base + ext;
  }
  for (const ext of CANDIDATE_EXTENSIONS) {
    const indexPath = path.join(base, `index${ext}`);
    if (fs.existsSync(indexPath)) return indexPath;
  }
  if (fs.existsSync(base) && fs.statSync(base).isFile()) return base;
  return null;
};

const parseFile = (filePath: string): ts.SourceFile | null => {
  if (!fs.existsSync(filePath)) return null;
  return ts.createSourceFile(filePath, fs.readFileSync(filePath, "utf8"), ts.ScriptTarget.Latest, true);
};

// Named imports in a file, e.g. `import { useDateTime as useDT } from "@/lib/datetime"`
// yields { localName: "useDT", importedName: "useDateTime", moduleSpecifier: "@/lib/datetime" }.
const namedImportsOf = (source: ts.SourceFile): NamedImport[] => {
  const imports: NamedImport[] = [];
  const visit = (node: ts.Node): void => {
    if (
      ts.isImportDeclaration(node) &&
      node.moduleSpecifier &&
      ts.isStringLiteral(node.moduleSpecifier) &&
      node.importClause?.namedBindings &&
      ts.isNamedImports(node.importClause.namedBindings)
    ) {
      for (const element of node.importClause.namedBindings.elements) {
        imports.push({
          localName: element.name.text,
          importedName: (element.propertyName ?? element.name).text,
          moduleSpecifier: node.moduleSpecifier.text,
        });
      }
    }
    ts.forEachChild(node, visit);
  };
  ts.forEachChild(source, visit);
  return imports;
};

const isExportedModifiers = (modifiers: readonly ts.ModifierLike[] | undefined): boolean =>
  modifiers?.some((m) => m.kind === ts.SyntaxKind.ExportKeyword) ?? false;

const bodyCallsIdentifier = (node: ts.Node, identifierName: string): boolean => {
  let calls = false;
  const visit = (n: ts.Node): void => {
    if (ts.isCallExpression(n) && ts.isIdentifier(n.expression) && n.expression.text === identifierName) {
      calls = true;
    }
    ts.forEachChild(n, visit);
  };
  visit(node);
  return calls;
};

// The body of the exported declaration named `exportName`, if it is a function declaration or a
// top-level `export const exportName = ...`. Used to scope the identifier-call check below to
// that single export instead of the whole file.
const exportedDeclarationBody = (node: ts.Node, exportName: string): ts.Node | null => {
  if (ts.isFunctionDeclaration(node) && node.name?.text === exportName && isExportedModifiers(node.modifiers)) {
    return node.body ?? null;
  }
  if (ts.isVariableStatement(node) && isExportedModifiers(node.modifiers)) {
    for (const decl of node.declarationList.declarations) {
      if (ts.isIdentifier(decl.name) && decl.name.text === exportName && decl.initializer) {
        return decl.initializer;
      }
    }
  }
  return null;
};

// True if `identifierName` is called as a function anywhere in the top-level body of the
// exported declaration named `exportName` in this file (e.g. useDateTime's body calling
// useUserSetting()). This is a body-scoped check, not whole-file, so unrelated exports
// in the same module (like a sibling useOptionalUserSetting) are not conflated.
const exportedDeclarationCallsIdentifier = (
  source: ts.SourceFile,
  exportName: string,
  identifierName: string,
): boolean => {
  let found = false;
  const visit = (node: ts.Node): void => {
    if (found) return;
    const body = exportedDeclarationBody(node, exportName);
    if (body) {
      found = bodyCallsIdentifier(body, identifierName);
      return;
    }
    ts.forEachChild(node, visit);
  };
  ts.forEachChild(source, visit);
  return found;
};

// True if this file re-exports FORBIDDEN_SYMBOL under `exportName`, e.g.
// `export { useUserSetting } from "@/hooks/useUserSetting"`.
const reExportsForbiddenSymbol = (source: ts.SourceFile, exportName: string): boolean => {
  let found = false;
  const visit = (node: ts.Node): void => {
    if (
      ts.isExportDeclaration(node) &&
      node.moduleSpecifier &&
      ts.isStringLiteral(node.moduleSpecifier) &&
      node.moduleSpecifier.text === FORBIDDEN_MODULE &&
      node.exportClause &&
      ts.isNamedExports(node.exportClause)
    ) {
      for (const element of node.exportClause.elements) {
        if (element.name.text === exportName && (element.propertyName ?? element.name).text === FORBIDDEN_SYMBOL) {
          found = true;
        }
      }
    }
    ts.forEachChild(node, visit);
  };
  ts.forEachChild(source, visit);
  return found;
};

// BFS over (file, exportedName) nodes: does importing `exportName` from `filePath` transitively
// reach a call to the real useUserSetting (as opposed to useOptionalUserSetting or other
// sibling exports of the same module)? Returns the chain of "file:exportName" hops, or null.
type GraphNode = { file: string; exportName: string };
const nodeKey = (n: GraphNode): string => `${n.file}#${n.exportName}`;
const nodeLabel = (rootDir: string, n: GraphNode): string => `${toRepoRelative(rootDir, n.file)}:${n.exportName}`;

// The imports of `node` that are actually used by its own exported declaration, i.e. the outgoing
// graph edges to follow next.
const outgoingImportsOf = (source: ts.SourceFile, node: GraphNode): NamedImport[] =>
  namedImportsOf(source).filter((imp) => exportedDeclarationCallsIdentifier(source, node.exportName, imp.localName));

type QueueEntry = { node: GraphNode; chain: string[] };
type VisitResult = { found: string[] } | { frontier: QueueEntry[] };

const foundAt = (rootDir: string, node: GraphNode, chain: string[]): VisitResult => ({
  found: [...chain, nodeLabel(rootDir, node), FORBIDDEN_MODULE],
});

// Expands one BFS node: either it (re-)exports the forbidden symbol directly (found), or its
// outgoing edges become the next frontier to search.
const visitNode = (rootDir: string, node: GraphNode, chain: string[]): VisitResult => {
  const source = parseFile(node.file);
  if (!source) return { frontier: [] };
  if (reExportsForbiddenSymbol(source, node.exportName)) return foundAt(rootDir, node, chain);

  const frontier: QueueEntry[] = [];
  for (const imp of outgoingImportsOf(source, node)) {
    if (imp.moduleSpecifier === FORBIDDEN_MODULE && imp.importedName === FORBIDDEN_SYMBOL) {
      return foundAt(rootDir, node, chain);
    }
    const resolved = resolveModule(rootDir, node.file, imp.moduleSpecifier);
    if (resolved) {
      frontier.push({
        node: { file: resolved, exportName: imp.importedName },
        chain: [...chain, nodeLabel(rootDir, node)],
      });
    }
  }
  return { frontier };
};

const findPathToForbiddenSymbol = (rootDir: string, filePath: string, exportName: string): string[] | null => {
  const start: GraphNode = { file: filePath, exportName };
  const visited = new Set<string>([nodeKey(start)]);
  const queue: QueueEntry[] = [{ node: start, chain: [] }];

  while (queue.length > 0) {
    const current = queue.shift()!;
    const result = visitNode(rootDir, current.node, current.chain);
    if ("found" in result) return result.found;
    for (const next of result.frontier) {
      if (!visited.has(nodeKey(next.node))) {
        visited.add(nodeKey(next.node));
        queue.push(next);
      }
    }
  }
  return null;
};

// Entry point for a notifications-tree file: for every named import it makes, check whether
// that specific imported symbol transitively resolves to useUserSetting.
const checkFile = (rootDir: string, filePath: string): Issue[] => {
  if (shouldSkip(filePath)) return [];
  const source = parseFile(filePath);
  if (!source) return [];
  if (hasReasonedExemption(source)) return [];

  for (const imp of namedImportsOf(source)) {
    if (imp.moduleSpecifier === FORBIDDEN_MODULE && imp.importedName === FORBIDDEN_SYMBOL) {
      return [buildIssue(rootDir, filePath, [toRepoRelative(rootDir, filePath), FORBIDDEN_MODULE])];
    }
    const resolved = resolveModule(rootDir, filePath, imp.moduleSpecifier);
    if (!resolved) continue;
    const chain = findPathToForbiddenSymbol(rootDir, resolved, imp.importedName);
    if (chain) {
      return [buildIssue(rootDir, filePath, [toRepoRelative(rootDir, filePath), ...chain])];
    }
  }
  return [];
};

const buildIssue = (rootDir: string, filePath: string, chain: string[]): Issue => ({
  file: toRepoRelative(rootDir, filePath),
  line: 1,
  message:
    `${NOTIFICATIONS_DIR} is mounted app-global in App.tsx, outside <Router> and therefore outside ` +
    "UserSettingProvider (mounted only under ProtectedRoute/AdminRoute). This file transitively " +
    `depends on ${FORBIDDEN_SYMBOL}, which throws for unauthenticated users: ${chain.join(" -> ")}. ` +
    "Use useOptionalUserSetting/useOptionalDateTime instead, or add a reasoned " +
    "`// lint: notification-preference-exempt - <reason>` comment.",
});

export const runCheck = (rootDir: string = process.cwd()): Issue[] =>
  collectRepositoryFiles([path.join(rootDir, NOTIFICATIONS_DIR)], { extensions: CANDIDATE_EXTENSIONS }).flatMap(
    (filePath) => checkFile(rootDir, filePath),
  );

if (isCli(import.meta.url)) {
  void runCli(runCheck, "No unowned UserSettingProvider dependency detected in the app-global notification tree.");
}
