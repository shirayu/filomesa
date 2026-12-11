import fs from "node:fs";
import path from "node:path";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";

export type Violation = {
  file: string;
  line: number;
  dynamicImportPath: string;
  resolvedPath: string;
  staticImporters: string[];
};

// regex: justified - parses repository source for repository analysis or contract tooling
const EXCLUDE_FILE_PATTERNS = [/\.test\.[tj]sx?$/, /\.testUtils\.[tj]sx?$/, /__tests__\//];

// lazy(() => import("...")) — capture the import specifier
// regex: justified - parses repository source for repository analysis or contract tooling
const LAZY_IMPORT_RE = /\blazy\s*\(\s*\(\s*\)\s*=>\s*import\(\s*["']([^"']+)["']/g;

// static: import ... from "..." and export ... from "..."
// regex: justified - parses repository source for repository analysis or contract tooling
const STATIC_IMPORT_RE = /(?:^|\n)\s*(?:import|export)\s+[^;'"]*?\s+from\s+["']([^"']+)["']/g;
// also bare: import "..."
// regex: justified - parses repository source for repository analysis or contract tooling
const BARE_IMPORT_RE = /(?:^|\n)\s*import\s+["']([^"']+)["']/g;

function isExcluded(filePath: string): boolean {
  return EXCLUDE_FILE_PATTERNS.some((re) => re.test(filePath));
}

/**
 * Resolve an import specifier to an absolute file path.
 * Handles @ alias (→ <frontendSrc>), relative paths, and index.ts fallback.
 */
function resolveImport(specifier: string, fromFile: string, frontendSrc: string): string | null {
  let resolved: string;

  if (specifier.startsWith("@/")) {
    resolved = path.join(frontendSrc, specifier.slice(2));
  } else if (specifier.startsWith(".")) {
    resolved = path.resolve(path.dirname(fromFile), specifier);
  } else {
    // third-party — skip
    return null;
  }

  // Try exact path first, then common extensions and index fallbacks
  const candidates = [
    resolved,
    `${resolved}.ts`,
    `${resolved}.tsx`,
    `${resolved}.js`,
    `${resolved}.jsx`,
    path.join(resolved, "index.ts"),
    path.join(resolved, "index.tsx"),
    path.join(resolved, "index.js"),
  ];

  for (const candidate of candidates) {
    if (fs.existsSync(candidate)) return candidate;
  }
  return null;
}

function getLineNumber(content: string, index: number): number {
  return content.slice(0, index).split("\n").length;
}

function collectStaticImporters(allFiles: string[], frontendSrc: string): Map<string, Set<string>> {
  const staticImporters = new Map<string, Set<string>>();

  const addStatic = (specifier: string, file: string) => {
    const resolved = resolveImport(specifier, file, frontendSrc);
    if (!resolved) return;
    if (!staticImporters.has(resolved)) staticImporters.set(resolved, new Set());
    staticImporters.get(resolved)!.add(file);
  };

  for (const file of allFiles) {
    if (isExcluded(file)) continue;
    const content = fs.readFileSync(file, "utf8");
    for (const re of [STATIC_IMPORT_RE, BARE_IMPORT_RE]) {
      re.lastIndex = 0;
      for (const m of matchAll(re, content)) {
        addStatic(m[1], file);
      }
    }
  }

  return staticImporters;
}

function collectViolations(
  allFiles: string[],
  frontendSrc: string,
  staticImporters: Map<string, Set<string>>,
): Violation[] {
  const violations: Violation[] = [];

  for (const file of allFiles) {
    if (isExcluded(file)) continue;
    const content = fs.readFileSync(file, "utf8");
    LAZY_IMPORT_RE.lastIndex = 0;

    for (const m of matchAll(LAZY_IMPORT_RE, content)) {
      const specifier = m[1];
      const resolved = resolveImport(specifier, file, frontendSrc);
      if (!resolved) continue;

      const importers = staticImporters.get(resolved);
      if (!importers || importers.size === 0) continue;

      const others = [...importers].filter((f) => f !== file);
      if (others.length === 0) continue;

      violations.push({
        file,
        line: getLineNumber(content, m.index),
        dynamicImportPath: specifier,
        resolvedPath: resolved,
        staticImporters: others,
      });
    }
  }

  return violations;
}

function matchAll(re: RegExp, content: string): RegExpExecArray[] {
  const results: RegExpExecArray[] = [];
  re.lastIndex = 0;
  let m = re.exec(content);
  while (m !== null) {
    results.push(m);
    m = re.exec(content);
  }
  return results;
}

export function runCheck(rootDir: string = process.cwd()): Violation[] {
  const frontendSrc = path.join(rootDir, "frontend", "src");

  if (!fs.existsSync(frontendSrc)) {
    throw new Error(`Frontend src directory not found: ${frontendSrc}`);
  }

  const allFiles = collectRepositoryFiles([frontendSrc], {
    extensions: [".ts", ".tsx", ".js", ".jsx"],
  });
  const staticImporters = collectStaticImporters(allFiles, frontendSrc);
  return collectViolations(allFiles, frontendSrc, staticImporters);
}

export function violationToIssue(violation: Violation, rootDir: string = process.cwd()): Issue {
  return {
    file: path.relative(rootDir, violation.file),
    line: violation.line,
    message: `Dynamic import of "${violation.dynamicImportPath}" is ineffective because it is also statically imported by: ${violation.staticImporters
      .map((importer) => path.relative(rootDir, importer))
      .join(", ")}`,
  };
}

function formatViolations(violations: Violation[], rootDir: string): void {
  for (const v of violations) {
    const rel = (p: string) => path.relative(rootDir, p);
    console.error(`[INEFFECTIVE_DYNAMIC_IMPORT] ${rel(v.file)}:${v.line}`);
    console.error(
      `  Dynamic import of "${v.dynamicImportPath}" is ineffective because it is also statically imported by:`,
    );
    for (const imp of v.staticImporters) {
      console.error(`    - ${rel(imp)}`);
    }
    console.error("");
  }
}

if (isCli(import.meta.url)) {
  const args = process.argv.slice(2);
  if (args.length < 1) {
    console.error("Usage: tsx check-ineffective-dynamic-imports.ts <frontend-path>");
    process.exit(1);
  }

  // args[0] is the frontend/ directory (e.g. "frontend" or "/repo/frontend")
  // runCheck expects the repo root, so strip one level
  const frontendDir = path.resolve(args[0]);
  const rootDir = frontendDir.endsWith("/src") ? path.dirname(path.dirname(frontendDir)) : path.dirname(frontendDir);
  void runCli(() => {
    const violations = runCheck(rootDir);
    formatViolations(violations, rootDir);
    return violations.map((violation) => violationToIssue(violation, rootDir));
  }, "No ineffective dynamic imports detected.");
}
