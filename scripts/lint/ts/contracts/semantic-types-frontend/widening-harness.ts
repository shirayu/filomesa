import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import ts from "@typescript/typescript6";
import { afterAll, expect } from "vitest";
import {
  debugExpressionWideningSummaryForExpression,
  type ExpressionWideningDebugSummary,
  type ExpressionWideningScanContext,
} from "./widening";
import {
  normalizeFixtureFiles,
  normalizeFixtureGroup,
  normalizeFixtureRelativePath,
  type WideningFixtureFile,
  type WideningFixtureGroup,
} from "./widening-harness-files";

export type { WideningFixtureFile, WideningFixtureGroup } from "./widening-harness-files";

export interface WideningFixtureProgram {
  readonly checker: ts.TypeChecker;
  readonly program: ts.Program;
  readonly sourceFile: ts.SourceFile;
  readonly sourceFiles: readonly ts.SourceFile[];
  readonly sourceFilesByPath: ReadonlyMap<string, ts.SourceFile>;
}

const tempDirs: string[] = [];
let wideningFixtureProgramConstructionCount = 0;

export const cleanupWideningFixtureTempDirs = (): void => {
  for (const dir of tempDirs.splice(0)) {
    fs.rmSync(dir, { recursive: true, force: true });
  }
};

// Keep fixture cleanup owned by the harness so callers cannot accidentally omit
// lifecycle cleanup when adding a new test file.
afterAll(cleanupWideningFixtureTempDirs);

export const wideningFixtureProgram = (source: string): WideningFixtureProgram => {
  return wideningFixtureProgramFromFiles([{ path: "sample.tsx", source }], "sample.tsx");
};

const WIDENING_COMPILER_OPTIONS: ts.CompilerOptions = {
  jsx: ts.JsxEmit.ReactJSX,
  module: ts.ModuleKind.NodeNext,
  moduleResolution: ts.ModuleResolutionKind.NodeNext,
  strict: true,
  target: ts.ScriptTarget.ES2022,
};

/**
 * Above this many per-call `wideningFixtureProgramFromFiles`/`wideningFixtureProgram` invocations in a
 * single test file, the caller is almost certainly driving a closed inventory (e.g.
 * `it.each(RESOLVER_INVENTORY_ROWS...)`) and should build one shared `ts.Program` per describe block via
 * `wideningFixtureProgramForGroups` instead. This is a per-test-file count, not a per-process count, since
 * vitest evaluates each test file in its own module instance. A test file with a genuine reason for more
 * per-call fixtures (many small one-off cases, or assertions that require detached Program instances) must
 * call `allowWideningFixtureCallCount` at module load time with the reason.
 */
const DEFAULT_PER_FILE_CALL_THRESHOLD = 8;
let perFileCallCount = 0;
let perFileCallThreshold = DEFAULT_PER_FILE_CALL_THRESHOLD;

/**
 * Raises this test file's allowed `wideningFixtureProgramFromFiles`/`wideningFixtureProgram` call count
 * above the shared-inventory default. Call once at module scope with a reason describing why the calls in
 * this file cannot share a single `ts.Program` via `wideningFixtureProgramForGroups` (e.g. a small, closed
 * set of one-off fixtures, or assertions that require genuinely independent Program instances).
 */
export const allowWideningFixtureCallCount = (count: number, _reason: string): void => {
  perFileCallThreshold = Math.max(perFileCallThreshold, count);
};

export const wideningFixtureCallCountForCurrentTestFile = (): number => perFileCallCount;

export const wideningFixtureProgramFromFiles = (
  files: readonly WideningFixtureFile[],
  entryFilePath: string,
): WideningFixtureProgram => {
  const normalizedFiles = normalizeFixtureFiles(files);
  const normalizedEntryFilePath = normalizeFixtureRelativePath(entryFilePath, "entry file path");
  const entryFile = normalizedFiles.find((file) => file.path === normalizedEntryFilePath);
  if (!entryFile) throw new Error(`entry fixture file is missing: ${normalizedEntryFilePath}`);
  perFileCallCount += 1;
  if (perFileCallCount > perFileCallThreshold) {
    throw new Error(
      `wideningFixtureProgramFromFiles/wideningFixtureProgram called ${perFileCallCount} times in this test file ` +
        `(allowed ${perFileCallThreshold}). This usually means an it.each over a closed inventory is rebuilding ` +
        "a full ts.Program per case; use wideningFixtureProgramForGroups to build one shared Program per " +
        "describe block instead. If this file genuinely needs more per-call fixtures, call " +
        "allowWideningFixtureCallCount(n, reason) once at module scope with the reason.",
    );
  }
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "semantic-widening-"));
  tempDirs.push(root);
  const rootFiles = normalizedFiles.map((file) => {
    const absoluteFile = path.join(root, file.path);
    fs.mkdirSync(path.dirname(absoluteFile), { recursive: true });
    fs.writeFileSync(absoluteFile, file.source);
    return absoluteFile;
  });
  const absoluteEntryFile = path.join(root, entryFile.path);
  const sourceFileByPath = new Map<string, ts.SourceFile>();
  const program = createWideningProgram(rootFiles);
  const checker = program.getTypeChecker();
  for (const file of normalizedFiles) {
    const sourceFile = program.getSourceFile(path.join(root, file.path));
    if (!sourceFile) throw new Error(`source file was not created: ${file.path}`);
    sourceFileByPath.set(file.path, sourceFile);
  }
  const sourceFile = program.getSourceFile(absoluteEntryFile);
  if (!sourceFile) throw new Error("source file was not created");
  return {
    checker,
    program,
    sourceFile,
    sourceFiles: [...sourceFileByPath.values()],
    sourceFilesByPath: sourceFileByPath,
  };
};

const createWideningProgram = (rootFiles: readonly string[]): ts.Program => {
  wideningFixtureProgramConstructionCount += 1;
  const program = ts.createProgram(rootFiles, WIDENING_COMPILER_OPTIONS);
  return program;
};

export interface WideningFixtureProgramGroup {
  readonly checker: ts.TypeChecker;
  readonly program: ts.Program;
  readonly sourceFile: ts.SourceFile;
  readonly sourceFiles: readonly ts.SourceFile[];
  readonly sourceFilesByPath: ReadonlyMap<string, ts.SourceFile>;
}

export const wideningFixtureProgramConstructionCountForCurrentTestFile = (): number =>
  wideningFixtureProgramConstructionCount;

/**
 * Builds a single ts.Program covering every group's fixture files, with each
 * group isolated in its own subdirectory so identically named local types
 * (e.g. `Alias`, `Box`) in different groups cannot collide. Callers that
 * would otherwise call `wideningFixtureProgramFromFiles` once per inventory
 * row inside `it.each` should build one shared program per describe block
 * instead, since `ts.createProgram` reconstructs the full compiler host
 * (including lib type-checking) on every call.
 */
export const wideningFixtureProgramForGroups = (
  groups: readonly WideningFixtureGroup[],
): ReadonlyMap<string, WideningFixtureProgramGroup> => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "semantic-widening-group-"));
  tempDirs.push(root);
  const normalizedGroups = groups.map(normalizeFixtureGroup);
  const groupIds = new Set<string>();
  for (const group of normalizedGroups) {
    if (groupIds.has(group.groupId)) throw new Error(`duplicate widening fixture group ID: ${group.groupId}`);
    groupIds.add(group.groupId);
  }
  const rootFiles: string[] = [];
  for (const group of normalizedGroups) {
    const groupRoot = path.join(root, group.groupId);
    for (const file of group.files) {
      const absoluteFile = path.join(groupRoot, file.path);
      fs.mkdirSync(path.dirname(absoluteFile), { recursive: true });
      fs.writeFileSync(absoluteFile, file.source);
      rootFiles.push(absoluteFile);
    }
  }
  const program = createWideningProgram(rootFiles);
  const checker = program.getTypeChecker();
  const result = new Map<string, WideningFixtureProgramGroup>();
  for (const group of normalizedGroups) {
    const groupRoot = path.join(root, group.groupId);
    const entryFile = path.join(groupRoot, group.entryFilePath);
    const sourceFile = program.getSourceFile(entryFile);
    if (!sourceFile) throw new Error(`source file was not created for group ${group.groupId}`);
    const sourceFilesByPath = new Map<string, ts.SourceFile>();
    for (const file of group.files) {
      const fixtureSourceFile = program.getSourceFile(path.join(groupRoot, file.path));
      if (!fixtureSourceFile) {
        throw new Error(`source file was not created for group ${group.groupId}: ${file.path}`);
      }
      sourceFilesByPath.set(file.path, fixtureSourceFile);
    }
    result.set(group.groupId, {
      checker,
      program,
      sourceFile,
      sourceFiles: [...sourceFilesByPath.values()],
      sourceFilesByPath,
    });
  }
  return result;
};

/** Looks up a shared fixture program built by `wideningFixtureProgramForGroups`, throwing if absent. */
export const requireWideningFixtureProgramForGroup = (
  programs: ReadonlyMap<string, WideningFixtureProgramGroup>,
  groupId: string,
): WideningFixtureProgramGroup => {
  const shared = programs.get(groupId);
  if (!shared) throw new Error(`missing shared program for ${groupId}`);
  return shared;
};

/**
 * Selects the unique expression whose source text matches `text`, excluding
 * the identifier in a declaration's own name position. Zero or multiple
 * matches are an ordinary test failure, not part of expected-failure scope.
 */
export const expressionByText = (sourceFile: ts.SourceFile, text: string): ts.Expression => {
  const matches: ts.Expression[] = [];
  const visit = (node: ts.Node): void => {
    if (ts.isExpression(node) && !isDeclarationName(node) && node.getText() === text) {
      matches.push(node);
    }
    ts.forEachChild(node, visit);
  };
  visit(sourceFile);
  if (matches.length === 0) {
    throw new Error(`expected exactly one expression matching ${JSON.stringify(text)}, found none`);
  }
  if (matches.length > 1) {
    throw new Error(`expected exactly one expression matching ${JSON.stringify(text)}, found ${matches.length}`);
  }
  const [match] = matches;
  if (!match) throw new Error("unreachable: matches.length === 1");
  return match;
};

const isDeclarationName = (node: ts.Node): boolean => {
  const { parent } = node;
  return (
    (ts.isVariableDeclaration(parent) || ts.isFunctionDeclaration(parent) || ts.isParameter(parent)) &&
    parent.name === node
  );
};

export const actualWideningSummary = (
  expression: ts.Expression,
  context: ExpressionWideningScanContext,
): ExpressionWideningDebugSummary => debugExpressionWideningSummaryForExpression(expression, context);

/**
 * Wraps only the actual-vs-expected comparison. Callers must run fixture
 * selectors, AST guards, and checker-state guards outside this function
 * (and outside any `it.fails` callback) so that a fixture-invariant failure
 * never reports as an expected failure.
 */
export const expectWideningSummary = (
  actual: ExpressionWideningDebugSummary,
  expected: ExpressionWideningDebugSummary,
): void => {
  expect(actual).toEqual(expected);
};
