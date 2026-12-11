import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";

const ALLOW_COMMENT = "lint: compat-export-ok -";

const GENERATED_PATH_SEGMENTS = [
  `${path.sep}types${path.sep}api${path.sep}`,
  `${path.sep}types${path.sep}workflow${path.sep}`,
];

let currentRootDir = process.cwd();

const isExcludedFile = (filePath: string): boolean => {
  if (path.basename(filePath).startsWith("index.")) return true;
  // regex: justified - parses repository source for repository analysis or contract tooling
  if (/(^|[\\/])__tests__([\\/])/.test(filePath)) return true;
  // regex: justified - parses repository source for repository analysis or contract tooling
  if (/(^|[\\/])__fixtures__([\\/])/.test(filePath)) return true;
  // regex: justified - parses repository source for repository analysis or contract tooling
  if (/\.test\.tsx?$/.test(filePath)) return true;
  // regex: justified - parses repository source for repository analysis or contract tooling
  if (/(^|[\\/])test-utils([\\/])/.test(filePath)) return true;
  return GENERATED_PATH_SEGMENTS.some((segment) => filePath.includes(segment));
};

/** Return true if `node` is a top-level statement that only re-exports from another module. */
const isReexportStatement = (node: ts.Statement): boolean =>
  ts.isExportDeclaration(node) && node.moduleSpecifier !== undefined;

/** Return true if the file's statements consist entirely of re-exports (plus nothing else). */
const isFacadeFile = (sourceFile: ts.SourceFile): boolean => {
  let hasReexport = false;
  for (const statement of sourceFile.statements) {
    if (isReexportStatement(statement)) {
      hasReexport = true;
      continue;
    }
    return false;
  }
  return hasReexport;
};

const hasAllowComment = (sourceFile: ts.SourceFile): boolean => {
  const fullText = sourceFile.getFullText();
  const firstExportStart = sourceFile.statements[0]?.getStart() ?? fullText.length;
  const precedingText = fullText.slice(0, firstExportStart);
  const markerIndex = precedingText.indexOf(ALLOW_COMMENT);
  if (markerIndex === -1) return false;
  const reason = precedingText
    .slice(markerIndex + ALLOW_COMMENT.length)
    // regex: justified - parses repository source for repository analysis or contract tooling
    .split(/\r?\n/, 1)[0]
    .trim();
  return reason.length > 0;
};

const checkFile = (filePath: string, issues: Issue[]): void => {
  const content = fs.readFileSync(filePath, "utf8");
  const sourceFile = ts.createSourceFile(filePath, content, ts.ScriptTarget.Latest, true);

  if (!isFacadeFile(sourceFile) || hasAllowComment(sourceFile)) return;

  issues.push({
    file: path.relative(currentRootDir, filePath),
    message:
      "file with no implementation of its own (only re-exports); remove it and have callers import the " +
      "owning module directly, or add '// lint: compat-export-ok - <reason>' above the first export if it " +
      "is a necessary layer/public-API boundary.",
  });
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] => {
  currentRootDir = rootDir;
  const issues: Issue[] = [];
  const targetDirs = [path.join(rootDir, "frontend", "src"), path.join(rootDir, "scripts")];

  for (const targetDir of targetDirs) {
    for (const file of collectRepositoryFiles([targetDir], { extensions: [".ts", ".tsx"] })) {
      if (isExcludedFile(file)) continue;
      checkFile(file, issues);
    }
  }

  return issues;
};

if (isCli(import.meta.url)) {
  void runCli(runCheck, "Compat exports (TypeScript) check passed.");
}
