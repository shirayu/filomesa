import fs from "node:fs";
import path from "node:path";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";

const CHECKER_EXCLUDED_DIRECTORIES = [".venv", ".venv-container", "__pycache__"];
const REQUESTS_METHODS = new Set(["get", "post", "put", "patch", "delete", "head", "options"]);
const S3_METHODS = new Set([
  "check_health",
  "copy_prefix",
  "create_bucket",
  "delete",
  "get",
  "get_url",
  "head_bucket",
  "head_object",
  "move",
  "move_prefix",
  "put",
]);

type CallSpan = {
  start: number;
  end: number;
  text: string;
};

const lineColumn = (source: string, pos: number): { line: number; column: number } => {
  const prefix = source.slice(0, pos);
  const lines = prefix.split("\n");
  return { line: lines.length, column: lines[lines.length - 1].length + 1 };
};

const skipTripleQuote = (source: string, i: number, q: string): number => {
  let j = i + 3;
  while (j < source.length) {
    if (source.slice(j, j + 3) === q) return j + 2;
    j += 1;
  }
  return source.length - 1;
};

const skipQuote = (source: string, i: number, q: string): number => {
  let j = i + 1;
  while (j < source.length) {
    if (source[j] === "\\") {
      j += 2;
      continue;
    }
    if (source[j] === q) return j;
    j += 1;
  }
  return source.length - 1;
};

const ignoredSpanEndAt = (source: string, i: number): number | null => {
  const tri = source.slice(i, i + 3);
  if (tri === "'''" || tri === '"""') {
    return skipTripleQuote(source, i, tri);
  }
  const ch = source[i];
  if (ch === "'" || ch === '"') {
    return skipQuote(source, i, ch);
  }
  if (ch === "#") {
    const end = source.indexOf("\n", i);
    return end === -1 ? source.length - 1 : end;
  }
  return null;
};

const isIgnoredPythonTextPosition = (source: string, pos: number): boolean => {
  let i = 0;
  while (i < pos) {
    const end = ignoredSpanEndAt(source, i);
    if (end !== null) {
      if (pos <= end) {
        return true;
      }
      i = end + 1;
      continue;
    }
    i += 1;
  }
  return false;
};

const findClosingParen = (source: string, openParen: number): number => {
  let depth = 0;
  let i = openParen;
  while (i < source.length) {
    const ch = source[i];
    const tri = source.slice(i, i + 3);
    if (tri === "'''" || tri === '"""') {
      i = skipTripleQuote(source, i, tri) + 1;
      continue;
    }
    if (ch === "'" || ch === '"') {
      i = skipQuote(source, i, ch) + 1;
      continue;
    }
    if (ch === "(") depth += 1;
    else if (ch === ")") {
      depth -= 1;
      if (depth === 0) return i;
    }
    i += 1;
  }
  return source.length - 1;
};

const callSpanFromOpenParen = (source: string, openParen: number): CallSpan => {
  const end = findClosingParen(source, openParen);
  return { start: openParen, end, text: source.slice(openParen, end + 1) };
};

const findCallSpans = (source: string, pattern: RegExp): CallSpan[] => {
  const spans: CallSpan[] = [];
  for (const match of source.matchAll(pattern)) {
    const matchText = match[0];
    const start = match.index ?? 0;
    if (isIgnoredPythonTextPosition(source, start)) continue;
    const openParen = start + matchText.lastIndexOf("(");
    spans.push(callSpanFromOpenParen(source, openParen));
  }
  return spans;
};

const containsPos = (spans: CallSpan[], pos: number): boolean =>
  spans.some((span) => span.start <= pos && pos <= span.end);

const addIssue = (
  issues: Issue[],
  rootDir: string,
  filePath: string,
  source: string,
  pos: number,
  message: string,
): void => {
  const { line, column } = lineColumn(source, pos);
  issues.push({
    file: path.relative(rootDir, filePath),
    line,
    column,
    message,
  });
};

const checkHttpTimeouts = (issues: Issue[], rootDir: string, filePath: string, source: string): void => {
  // regex: justified - parses repository source for repository analysis or contract tooling
  for (const match of source.matchAll(/\brequests\.(get|post|put|patch|delete|head|options)\s*\(/g)) {
    const method = match[1];
    if (!REQUESTS_METHODS.has(method)) continue;

    const start = match.index ?? 0;
    if (isIgnoredPythonTextPosition(source, start)) continue;
    const span = callSpanFromOpenParen(source, start + match[0].lastIndexOf("("));
    // regex: justified - parses repository source for repository analysis or contract tooling
    if (!/\btimeout\s*=/.test(span.text)) {
      addIssue(issues, rootDir, filePath, source, start, `requests.${method}() must pass timeout= in tests.`);
    }
  }

  // regex: justified - parses repository source for repository analysis or contract tooling
  for (const match of source.matchAll(/\b(?:urllib\.request|request)\.urlopen\s*\(/g)) {
    const start = match.index ?? 0;
    if (isIgnoredPythonTextPosition(source, start)) continue;
    const span = callSpanFromOpenParen(source, start + match[0].lastIndexOf("("));
    // regex: justified - parses repository source for repository analysis or contract tooling
    if (!/\btimeout\s*=/.test(span.text)) {
      addIssue(issues, rootDir, filePath, source, start, "urlopen() must pass timeout= in tests.");
    }
  }
};

const checkS3AwaitGuards = (issues: Issue[], rootDir: string, filePath: string, source: string): void => {
  const relativePath = path.relative(rootDir, filePath).split(path.sep).join("/");
  if (!relativePath.startsWith("tests/integration/storage/")) return;
  if (!source.includes("S3StorageService") && !source.includes("aioboto3")) return;

  // regex: justified - parses repository source for repository analysis or contract tooling
  const guardedSpans = findCallSpans(source, /\b_await_with_timeout\s*\(/g);
  // regex: justified - parses repository source for repository analysis or contract tooling
  for (const match of source.matchAll(/\bawait\s+(?:[a-zA-Z_][\w]*\.)?([a-zA-Z_][\w]*)\s*\(/g)) {
    const method = match[1];
    if (!S3_METHODS.has(method)) continue;

    const start = match.index ?? 0;
    if (isIgnoredPythonTextPosition(source, start)) continue;
    if (containsPos(guardedSpans, start)) continue;

    addIssue(
      issues,
      rootDir,
      filePath,
      source,
      start,
      `S3/SeaweedFS await for ${method}() must be wrapped in _await_with_timeout(...).`,
    );
  }
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] => {
  const issues: Issue[] = [];
  const testDir = path.join(rootDir, "tests");
  for (const filePath of collectRepositoryFiles([testDir], {
    additionalExcludedDirectories: CHECKER_EXCLUDED_DIRECTORIES,
    extensions: [".py"],
  })) {
    const source = fs.readFileSync(filePath, "utf8");
    checkHttpTimeouts(issues, rootDir, filePath, source);
    checkS3AwaitGuards(issues, rootDir, filePath, source);
  }
  return issues;
};

if (isCli(import.meta.url)) {
  void runCli(runCheck, "All test external I/O calls have timeout guards.");
}
