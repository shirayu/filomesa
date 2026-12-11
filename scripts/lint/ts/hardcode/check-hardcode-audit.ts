import fs from "node:fs";
import path from "node:path";
import { isCli, runReportCli, runTextReportCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";

type Category =
  | "sentinel_literal"
  | "localhost_port"
  | "tmp_path"
  | "secret_like_value"
  | "provider_url"
  | "numeric_default";

type Scope = "source" | "test" | "docs" | "config" | "script";

type Finding = {
  category: Category;
  scope: Scope;
  file: string;
  line: number;
  column: number;
  match: string;
};

type CategorySummary = {
  category: Category;
  count: number;
  reported: number;
  byScope: Partial<Record<Scope, number>>;
};

export type HardcodeAuditReport = {
  total: number;
  reported: number;
  categories: CategorySummary[];
  findings: Finding[];
};

type RunOptions = {
  maxFindingsPerCategory?: number;
};

const EXEMPT_COMMENT = "lint: hardcode-exempt -";
const CHECKER_EXCLUDED_DIRECTORIES = [
  ".mypy_cache",
  ".pytest_cache",
  ".ruff_cache",
  ".task",
  ".venv",
  ".venv-container",
];
const TEXT_EXTENSIONS = new Set([
  ".css",
  ".env",
  ".example",
  ".html",
  ".js",
  ".json",
  ".md",
  ".mjs",
  ".py",
  ".sh",
  ".toml",
  ".ts",
  ".tsx",
  ".txt",
  ".yaml",
  ".yml",
]);

const SCAN_ROOTS = [".github", "containers", "docs", "frontend/src", "filomesa", "scripts", "taskfiles", "tests"];

const CATEGORY_PATTERNS: Array<{ category: Category; pattern: RegExp }> = [
  {
    category: "provider_url",
    pattern:
      // regex: justified - parses repository source for repository analysis or contract tooling
      /https?:\/\/(?:api\.openai\.com|generativelanguage\.googleapis\.com|api\.anthropic\.com|localhost:\d+\/v1|127\.0\.0\.1:\d+\/v1)/g,
  },
  // regex: justified - parses repository source for repository analysis or contract tooling
  { category: "localhost_port", pattern: /\b(?:https?:\/\/)?(?:localhost|127\.0\.0\.1|0\.0\.0\.0):\d+\b/g },
  // regex: justified - parses repository source for repository analysis or contract tooling
  { category: "tmp_path", pattern: /(^|[^A-Za-z0-9_])\/tmp(?:\/|$|[^A-Za-z0-9_])/g },
  // regex: justified - parses repository source for repository analysis or contract tooling
  { category: "sentinel_literal", pattern: /__[\w-]+__/g },
  {
    category: "secret_like_value",
    // regex: justified - parses repository source for repository analysis or contract tooling
    pattern: /\b(?:password|secret|token|pepper|access_key|access-key)\b[\w\s.-]{0,40}(?:=|:)\s*["'][^"'\s]{4,}["']/gi,
  },
  {
    category: "numeric_default",
    pattern:
      // regex: justified - parses repository source for repository analysis or contract tooling
      /\b(?:DEFAULT|Default|default|MAX|Max|max|MIN|Min|min|LIMIT|Limit|limit|TIMEOUT|Timeout|timeout)[\w\s.-]{0,50}(?:=|:)\s*\d+(?:_\d+)*(?:\.\d+)?\b/g,
  },
];

const toRepoRelative = (rootDir: string, filePath: string): string =>
  // regex: justified - parses repository source for repository analysis or contract tooling
  path.relative(rootDir, filePath).replace(/\\/g, "/");

const isGeneratedFile = (relativePath: string): boolean => {
  const basename = path.basename(relativePath);
  return basename.includes(".gen.") || basename.endsWith(".generated.ts") || relativePath.includes("/generated/");
};

const isExcludedFile = (relativePath: string): boolean => {
  if (isGeneratedFile(relativePath)) return true;
  if (relativePath.startsWith("frontend/src/locales/")) return true;
  return false;
};

const isTextFile = (filePath: string): boolean => {
  const basename = path.basename(filePath);
  if (basename.startsWith(".env")) return true;
  return TEXT_EXTENSIONS.has(path.extname(filePath));
};

const scopeFor = (relativePath: string): Scope => {
  if (relativePath.startsWith("docs/")) return "docs";
  // regex: justified - parses repository source for repository analysis or contract tooling
  if (relativePath.startsWith("tests/") || /\.test\.[tj]sx?$/.test(relativePath)) return "test";
  if (relativePath.startsWith("scripts/")) return "script";
  if (
    relativePath.startsWith(".github/") ||
    relativePath.startsWith("containers/") ||
    relativePath.startsWith("taskfiles/")
  ) {
    return "config";
  }
  return "source";
};

const columnOf = (line: string, match: RegExpExecArray): number => {
  const offset = match[1] && match[0].startsWith(match[1]) ? match[1].length : 0;
  return line.indexOf(match[0], match.index) + offset + 1;
};

const matchedText = (match: RegExpExecArray): string => match[0].trim();

const scanFile = (rootDir: string, filePath: string): Finding[] => {
  const relativePath = toRepoRelative(rootDir, filePath);
  if (isExcludedFile(relativePath)) return [];

  const scope = scopeFor(relativePath);
  // regex: justified - parses repository source for repository analysis or contract tooling
  const lines = fs.readFileSync(filePath, "utf8").split(/\r?\n/);
  const findings: Finding[] = [];

  lines.forEach((line, lineIndex) => {
    if (line.includes(EXEMPT_COMMENT)) return;
    for (const { category, pattern } of CATEGORY_PATTERNS) {
      pattern.lastIndex = 0;
      for (let match = pattern.exec(line); match !== null; match = pattern.exec(line)) {
        findings.push({
          category,
          scope,
          file: relativePath,
          line: lineIndex + 1,
          column: columnOf(line, match),
          match: matchedText(match),
        });
      }
    }
  });

  return findings;
};

const summarize = (findings: Finding[], reportedFindings: Finding[]): CategorySummary[] =>
  CATEGORY_PATTERNS.map(({ category }) => {
    const categoryFindings = findings.filter((finding) => finding.category === category);
    const reported = reportedFindings.filter((finding) => finding.category === category).length;
    const byScope: Partial<Record<Scope, number>> = {};
    for (const finding of categoryFindings) {
      byScope[finding.scope] = (byScope[finding.scope] ?? 0) + 1;
    }
    return { category, count: categoryFindings.length, reported, byScope };
  }).filter((summary) => summary.count > 0);

const limitFindings = (findings: Finding[], maxFindingsPerCategory: number): Finding[] => {
  const counts = new Map<Category, number>();
  return findings.filter((finding) => {
    const count = counts.get(finding.category) ?? 0;
    if (count >= maxFindingsPerCategory) return false;
    counts.set(finding.category, count + 1);
    return true;
  });
};

export const runCheck = (rootDir: string = process.cwd(), options: RunOptions = {}): HardcodeAuditReport => {
  const maxFindingsPerCategory = options.maxFindingsPerCategory ?? 25;
  const findings = SCAN_ROOTS.flatMap((scanRoot) =>
    collectRepositoryFiles([path.join(rootDir, scanRoot)], {
      additionalExcludedDirectories: CHECKER_EXCLUDED_DIRECTORIES,
      includeFile: isTextFile,
    }),
  )
    .flatMap((filePath) => scanFile(rootDir, filePath))
    .sort((a, b) => a.file.localeCompare(b.file) || a.line - b.line || a.column - b.column);
  const reportedFindings = limitFindings(findings, maxFindingsPerCategory);

  return {
    total: findings.length,
    reported: reportedFindings.length,
    categories: summarize(findings, reportedFindings),
    findings: reportedFindings,
  };
};

export const formatSummary = (report: HardcodeAuditReport): string => {
  const categories = report.categories.map((summary) => `${summary.category}=${summary.count}`).join(", ");
  return `Hardcode audit summary: total=${report.total}${categories ? ` (${categories})` : ""}. Run task lint:hardcode:audit for sampled findings.`;
};

if (isCli(import.meta.url)) {
  const mode = process.argv.includes("--summary") ? "summary" : "audit";
  if (mode === "summary") {
    void runTextReportCli(() => formatSummary(runCheck(process.cwd(), { maxFindingsPerCategory: 0 })));
  } else {
    void runReportCli(runCheck);
  }
}
