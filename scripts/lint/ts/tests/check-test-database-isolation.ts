import fs from "node:fs";
import path from "node:path";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";

const INTEGRATION_TESTS_DIR = path.join("tests", "integration");
const SHARED_DATABASE_FIXTURE = "integration_database_url";
const EXEMPTION = "lint: shared-db-lifespan-exempt -";

const leadingSpaces = (line: string): number => line.length - line.trimStart().length;

const findFunctionEnd = (lines: string[], start: number, indentation: number): number => {
  for (let index = start + 1; index < lines.length; index += 1) {
    const line = lines[index];
    if (line.trim() === "" || line.trimStart().startsWith("#")) continue;
    if (leadingSpaces(line) <= indentation) return index;
  }
  return lines.length;
};

const findSignatureEnd = (lines: string[], start: number): number => {
  let parenDepth = 0;
  for (let index = start; index < lines.length; index += 1) {
    for (const character of lines[index]) {
      if (character === "(") parenDepth += 1;
      if (character === ")") parenDepth -= 1;
    }
    if (parenDepth === 0 && lines[index].includes(":")) return index;
  }
  return start;
};

const hasLifespanStartup = (source: string): boolean =>
  // regex: justified - parses repository source for repository analysis or contract tooling
  /\bTestClient\s*\(/.test(source) || /\bcreate_app_factory\s*\(/.test(source);

const checkFile = (filePath: string, rootDir: string): Issue[] => {
  const source = fs.readFileSync(filePath, "utf8");
  const lines = source.split("\n");
  const issues: Issue[] = [];

  for (let index = 0; index < lines.length; index += 1) {
    // regex: justified - parses repository source for repository analysis or contract tooling
    const definition = /^(\s*)(?:async\s+)?def\s+(test_[A-Za-z0-9_]*)\s*\(/.exec(lines[index]);
    if (definition === null) continue;

    const signatureEnd = findSignatureEnd(lines, index);
    const signature = lines.slice(index, signatureEnd + 1).join("\n");
    // regex: justified - parses repository source for repository analysis or contract tooling
    if (!new RegExp(`\\b${SHARED_DATABASE_FIXTURE}\\b`).test(signature)) continue;

    const functionEnd = findFunctionEnd(lines, signatureEnd, definition[1].length);
    const functionSource = lines.slice(index, functionEnd).join("\n");
    if (!hasLifespanStartup(functionSource)) continue;
    if (functionSource.includes(EXEMPTION)) continue;

    issues.push({
      file: path.relative(rootDir, filePath),
      line: index + 1,
      column: definition[1].length + 1,
      message:
        `${definition[2]} starts an application lifespan while using the session-scoped ` +
        `${SHARED_DATABASE_FIXTURE} fixture. Startup can commit persistent state shared with later tests. ` +
        "Use empty_database_url or another dedicated database fixture.",
    });
  }

  return issues;
};

export const runCheck = (rootDir: string = process.cwd()): Issue[] => {
  const testsDir = path.join(rootDir, INTEGRATION_TESTS_DIR);
  return collectRepositoryFiles([testsDir], { extensions: [".py"] }).flatMap((filePath) =>
    checkFile(filePath, rootDir),
  );
};

if (isCli(import.meta.url)) {
  void runCli(runCheck, "Integration tests isolate application lifespan database writes.");
}
