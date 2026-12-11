import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";

const MARKER = "<!-- implementation-symbols";
const END_MARKER = "-->";
const PURPOSE_LINES = [
  "Purpose: List every concrete implementation symbol referenced by this page so",
  "repository checks can detect drift between the documentation and the code.",
  "Keep this manifest in sync when referenced symbols are added, renamed, moved,",
  "or removed. This block is machine-readable and does not define a public API.",
] as const;
// regex: justified - parses repository source for repository analysis or contract tooling
const MARKDOWN_FENCE_PATTERN = /^ {0,3}(`{3,}|~{3,})/;
// regex: justified - parses repository source for repository analysis or contract tooling
const SOURCE_PATTERN = /^([A-Za-z0-9_./-]+\.(?:py|ts|tsx)):$/;
// regex: justified - parses repository source for repository analysis or contract tooling
const SYMBOL_PATTERN = /^ {2}- ([A-Za-z_$][A-Za-z0-9_$]*)$/;

type ManifestSymbol = {
  line: number;
  name: string;
};

type ManifestSource = {
  docFile: string;
  path: string;
  symbols: ManifestSymbol[];
};

type ParseResult = {
  issues: Issue[];
  sources: ManifestSource[];
};

const relativePath = (rootDir: string, filePath: string): string =>
  path.relative(rootDir, filePath).replaceAll(path.sep, "/");

const manifestIssue = (docFile: string, line: number, message: string): Issue => ({
  file: docFile,
  line,
  column: 1,
  message: `Invalid implementation-symbols manifest: ${message}`,
});

const isSorted = (values: readonly string[]): boolean =>
  values.every((value, index) => index === 0 || values[index - 1] <= value);

type ManifestBounds = {
  end: number;
  rowsStart: number;
  start: number;
};

const manifestMarkerIndexes = (lines: string[]): number[] => {
  const indexes: number[] = [];
  let fenceCharacter: string | undefined;
  for (const [index, line] of lines.entries()) {
    const fence = MARKDOWN_FENCE_PATTERN.exec(line);
    if (fence) {
      if (fenceCharacter === undefined) fenceCharacter = fence[1][0];
      else if (fence[1][0] === fenceCharacter) fenceCharacter = undefined;
      continue;
    }
    if (fenceCharacter === undefined && line.trim() === MARKER) indexes.push(index);
  }
  return indexes;
};

const manifestBounds = (lines: string[], docFile: string): ManifestBounds | Issue => {
  const markerIndexes = manifestMarkerIndexes(lines);
  if (markerIndexes.length > 1) {
    return manifestIssue(docFile, markerIndexes[1] + 1, "the marker must appear exactly once");
  }

  const start = markerIndexes[0];
  // regex: justified - parses repository source for repository analysis or contract tooling
  const firstHeading = lines.findIndex((line) => /^#{1,6}\s/.test(line));
  if (firstHeading !== -1 && start > firstHeading) {
    return manifestIssue(docFile, start + 1, "the manifest must appear before the first heading");
  }
  const end = lines.findIndex((line, index) => index > start && line.trim() === END_MARKER);
  if (end === -1) {
    return manifestIssue(docFile, start + 1, "the closing marker is missing");
  }

  const expectedPrefix = [...PURPOSE_LINES, ""];
  const actualPrefix = lines.slice(start + 1, start + 1 + expectedPrefix.length);
  if (
    actualPrefix.length !== expectedPrefix.length ||
    actualPrefix.some((line, index) => line !== expectedPrefix[index])
  ) {
    return manifestIssue(docFile, start + 2, "the required Purpose text must appear verbatim");
  }
  return { end, rowsStart: start + 1 + expectedPrefix.length, start };
};

const parseManifestRows = (lines: string[], docFile: string, bounds: ManifestBounds): ManifestSource[] | Issue => {
  const sources: ManifestSource[] = [];
  let current: ManifestSource | undefined;
  for (let index = bounds.rowsStart; index < bounds.end; index += 1) {
    const line = lines[index];
    const sourceMatch = SOURCE_PATTERN.exec(line);
    if (sourceMatch) {
      current = { docFile, path: sourceMatch[1], symbols: [] };
      sources.push(current);
      continue;
    }
    const symbolMatch = SYMBOL_PATTERN.exec(line);
    if (symbolMatch && current) {
      current.symbols.push({ line: index + 1, name: symbolMatch[1] });
      continue;
    }
    return manifestIssue(docFile, index + 1, `unexpected line ${JSON.stringify(line)}`);
  }
  return sources;
};

const validateManifestSources = (
  sources: ManifestSource[],
  docFile: string,
  bounds: ManifestBounds,
): Issue | undefined => {
  if (sources.length === 0) {
    return manifestIssue(docFile, bounds.rowsStart + 1, "at least one source is required");
  }
  const sourcePaths = sources.map((source) => source.path);
  if (new Set(sourcePaths).size !== sourcePaths.length) {
    return manifestIssue(docFile, bounds.start + 1, "source paths must be unique");
  }
  if (!isSorted(sourcePaths)) {
    return manifestIssue(docFile, bounds.start + 1, "source paths must be sorted");
  }
  for (const source of sources) {
    if (path.isAbsolute(source.path) || source.path.split("/").includes("..")) {
      return manifestIssue(docFile, bounds.start + 1, `source path must be repository-relative: ${source.path}`);
    }
    const names = source.symbols.map((symbol) => symbol.name);
    if (names.length === 0) {
      return manifestIssue(docFile, bounds.start + 1, `source must list at least one symbol: ${source.path}`);
    }
    if (new Set(names).size !== names.length) {
      return manifestIssue(docFile, source.symbols[0].line, `symbols must be unique for ${source.path}`);
    }
    if (!isSorted(names)) {
      return manifestIssue(docFile, source.symbols[0].line, `symbols must be sorted for ${source.path}`);
    }
  }
  return undefined;
};

export const parseManifest = (content: string, docFile: string): ParseResult => {
  // regex: justified - parses repository source for repository analysis or contract tooling
  const lines = content.split(/\r?\n/);
  if (manifestMarkerIndexes(lines).length === 0) return { issues: [], sources: [] };
  const bounds = manifestBounds(lines, docFile);
  if ("message" in bounds) return { issues: [bounds], sources: [] };
  const sources = parseManifestRows(lines, docFile, bounds);
  if (!Array.isArray(sources)) return { issues: [sources], sources: [] };
  const issue = validateManifestSources(sources, docFile, bounds);
  if (issue) return { issues: [issue], sources: [] };
  return { issues: [], sources };
};

const bindingNames = (name: ts.BindingName): string[] => {
  if (ts.isIdentifier(name)) return [name.text];
  return name.elements.flatMap((element) => (ts.isOmittedExpression(element) ? [] : bindingNames(element.name)));
};

const namedDeclaration = (statement: ts.Statement): string | undefined => {
  if (
    ts.isTypeAliasDeclaration(statement) ||
    ts.isInterfaceDeclaration(statement) ||
    ts.isClassDeclaration(statement) ||
    ts.isEnumDeclaration(statement) ||
    ts.isFunctionDeclaration(statement)
  ) {
    return statement.name?.text;
  }
  return undefined;
};

const statementNames = (statement: ts.Statement): string[] => {
  const direct = namedDeclaration(statement);
  if (direct) return [direct];
  if (ts.isVariableStatement(statement)) {
    return statement.declarationList.declarations.flatMap((declaration) => bindingNames(declaration.name));
  }
  if (ts.isExportDeclaration(statement) && statement.exportClause && ts.isNamedExports(statement.exportClause)) {
    return statement.exportClause.elements.map((element) => element.name.text);
  }
  return [];
};

export const typescriptDeclarations = (source: string, fileName: string): Set<string> => {
  const sourceFile = ts.createSourceFile(
    fileName,
    source,
    ts.ScriptTarget.Latest,
    true,
    fileName.endsWith(".tsx") ? ts.ScriptKind.TSX : ts.ScriptKind.TS,
  );
  return new Set(sourceFile.statements.flatMap(statementNames));
};

const pythonCodeLines = (source: string): string[] => {
  let delimiter: "'''" | '\"\"\"' | undefined;
  // regex: justified - parses repository source for repository analysis or contract tooling
  return source.split(/\r?\n/).map((line) => {
    let visible = "";
    let cursor = 0;
    while (cursor < line.length) {
      if (delimiter) {
        const close = line.indexOf(delimiter, cursor);
        if (close === -1) return visible;
        cursor = close + delimiter.length;
        delimiter = undefined;
        continue;
      }
      const single = line.indexOf("'''", cursor);
      const double = line.indexOf('"""', cursor);
      const positions = [single, double].filter((position) => position >= 0);
      if (positions.length === 0) return visible + line.slice(cursor);
      const open = Math.min(...positions);
      visible += line.slice(cursor, open);
      delimiter = open === single ? "'''" : '"""';
      cursor = open + delimiter.length;
    }
    return visible;
  });
};

export const pythonDeclarations = (source: string): Set<string> => {
  const names = new Set<string>();
  for (const line of pythonCodeLines(source)) {
    // regex: justified - parses repository source for repository analysis or contract tooling
    const declaration = /^(?:async\s+def|def|class)\s+([A-Za-z_]\w*)\b/.exec(line);
    if (declaration) {
      names.add(declaration[1]);
      continue;
    }
    // regex: justified - parses repository source for repository analysis or contract tooling
    const assignment = /^([A-Za-z_]\w*)\s*(?::[^=]+)?=/.exec(line);
    if (assignment) names.add(assignment[1]);
    // regex: justified - parses repository source for repository analysis or contract tooling
    const fromImport = /^from\s+[.A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*\s+import\s+(.+)$/.exec(line);
    if (fromImport) {
      for (const item of fromImport[1].split(",")) {
        // regex: justified - parses repository source for repository analysis or contract tooling
        const imported = /^(?:[A-Za-z_]\w*)(?:\s+as\s+([A-Za-z_]\w*))?$/.exec(item.trim());
        if (imported) names.add(imported[1] ?? item.trim());
      }
    }
  }
  return names;
};

const declarationsFor = (sourcePath: string, content: string): Set<string> => {
  if (sourcePath.endsWith(".py")) return pythonDeclarations(content);
  return typescriptDeclarations(content, sourcePath);
};

const sourceIssues = (rootDir: string, source: ManifestSource, declarationCache: Map<string, Set<string>>): Issue[] => {
  const absoluteSource = path.join(rootDir, source.path);
  if (!fs.existsSync(absoluteSource) || !fs.statSync(absoluteSource).isFile()) {
    return [
      {
        file: source.docFile,
        line: source.symbols[0].line,
        column: 1,
        message: `Implementation source does not exist: ${source.path}`,
      },
    ];
  }
  let declarations = declarationCache.get(source.path);
  if (!declarations) {
    declarations = declarationsFor(source.path, fs.readFileSync(absoluteSource, "utf8"));
    declarationCache.set(source.path, declarations);
  }
  return source.symbols.flatMap((symbol) =>
    declarations.has(symbol.name)
      ? []
      : [
          {
            file: source.docFile,
            line: symbol.line,
            column: 1,
            message: `Implementation symbol ${JSON.stringify(symbol.name)} is not declared by ${source.path}.`,
          },
        ],
  );
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] => {
  const docsRoot = path.join(rootDir, "docs");
  const parsed = collectRepositoryFiles([docsRoot], { extensions: [".md"] })
    .sort()
    .map((docPath) => ({
      docPath,
      result: parseManifest(fs.readFileSync(docPath, "utf8"), relativePath(rootDir, docPath)),
    }));
  const issues = parsed.flatMap(({ result }) => result.issues);
  const declarationCache = new Map<string, Set<string>>();
  for (const { result } of parsed) {
    if (result.issues.length === 0) {
      issues.push(...result.sources.flatMap((source) => sourceIssues(rootDir, source, declarationCache)));
    }
  }
  return issues;
};

if (isCli(import.meta.url)) {
  void runCli(runCheck, "Documentation implementation symbols are valid.");
}
