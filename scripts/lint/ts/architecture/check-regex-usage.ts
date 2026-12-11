import fs from "node:fs";
import path from "node:path";
import ts from "@typescript/typescript6";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";

type Scope = "frontend" | "non-production";
type CandidateKind = "typescript-regex-literal" | "typescript-regexp-constructor" | "typescript-schema-regex";
type PolicyRow = {
  id: string;
  source_locator: string;
  scope: string;
  construct: string;
  candidate_counts: Record<string, number>;
  disposition: string;
  owner: string;
  source_of_truth: string;
  generator: string;
  consumer: string;
  proof: string;
  status: string;
  introduced_by: string;
  expiry_or_follow_up: string;
};
type Policy = { version: number; rows: PolicyRow[] };
type Candidate = { file: string; line: number; column: number; kind: CandidateKind; justified: boolean };

const POLICY_PATH = "config/policy/regex-usage.json";
const JUSTIFIED_MARKER = "regex: justified -";
const KINDS = new Set<CandidateKind>([
  "typescript-regex-literal",
  "typescript-regexp-constructor",
  "typescript-schema-regex",
]);
const DISPOSITIONS = new Set([
  "replace",
  "public-contract-exception",
  "generated-contract-exception",
  "analysis-implementation-exception",
  "migration-pending",
]);

const publicExceptionContract = (source: string, row: PolicyRow): [string, string, string] | undefined => {
  if (
    source !== "filomesa/domain/value_objects/workflow_definition_models.py" &&
    !source.startsWith("frontend/src/features/chat/automation/")
  ) {
    return undefined;
  }
  return [row.source_locator, "workflow-runtime", "workflow type generator"];
};

const generatedExceptionContract = (source: string, row: PolicyRow): [string, string, string] | undefined => {
  if (source.startsWith("filomesa/domain/")) return [row.source_locator, "backend-domain", "OpenAPI generation"];
  if (source.startsWith("frontend/src/types/api/") || source.startsWith("frontend/src/types/setup-api/")) {
    return ["backend OpenAPI schema", "api-contracts", "openapi-ts"];
  }
  if (source === "frontend/src/types/semantic-types.gen.ts") {
    return ["config/policy/semantic-types.json", "semantic-types", "semantic type generator"];
  }
  return undefined;
};

const analysisExceptionContract = (source: string, row: PolicyRow): [string, string, string] | undefined => {
  const owners: Record<string, string> = {
    "filomesa/infrastructure/database/migrations.py": "database-tooling",
    "filomesa/infrastructure/server/startup_report.py": "server-runtime",
    "frontend/src/test/utils/semantic-type-builders.ts": "frontend-test-support",
  };
  const owner = owners[source];
  return owner ? [row.source_locator, owner, "none"] : undefined;
};

const expectedExceptionContract = (row: PolicyRow): [string, string, string] | undefined => {
  if (row.disposition === "public-contract-exception") return publicExceptionContract(row.source_locator, row);
  if (row.disposition === "generated-contract-exception") {
    return generatedExceptionContract(row.source_locator, row);
  }
  if (row.disposition === "analysis-implementation-exception") {
    return analysisExceptionContract(row.source_locator, row);
  }
  return undefined;
};

const exceptionContractIssues = (rootDir: string, row: PolicyRow): Issue[] => {
  if (!row.disposition.endsWith("exception")) return [];
  const expected = expectedExceptionContract(row);
  if (!expected) {
    return [
      { file: row.source_locator, message: `exception source is not covered by its disposition contract: ${row.id}` },
    ];
  }

  const issues: Issue[] = [];
  const [expectedSource, expectedOwner, expectedGenerator] = expected;
  if (row.source_of_truth !== expectedSource || row.owner !== expectedOwner || row.generator !== expectedGenerator) {
    issues.push({
      file: row.source_locator,
      message: `exception metadata does not match its source contract: ${row.id}`,
    });
  }
  if (row.source_of_truth !== "backend OpenAPI schema" && !fs.existsSync(path.join(rootDir, row.source_of_truth))) {
    issues.push({ file: row.source_locator, message: `exception source_of_truth does not exist: ${row.id}` });
  }
  if (!fs.existsSync(path.join(rootDir, row.proof))) {
    issues.push({ file: row.source_locator, message: `exception proof does not exist: ${row.id}` });
  }
  return issues;
};

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === "object" && value !== null && !Array.isArray(value);

const isPolicyRow = (value: unknown): value is PolicyRow => {
  if (!isRecord(value) || !isRecord(value.candidate_counts)) return false;
  const stringFields = [
    "id",
    "source_locator",
    "scope",
    "construct",
    "disposition",
    "owner",
    "source_of_truth",
    "generator",
    "consumer",
    "proof",
    "status",
    "introduced_by",
    "expiry_or_follow_up",
  ];
  return stringFields.every((field) => typeof value[field] === "string");
};

const loadPolicy = (rootDir: string): { policy?: Policy; issues: Issue[] } => {
  const policyPath = path.join(rootDir, POLICY_PATH);
  try {
    const payload: unknown = JSON.parse(fs.readFileSync(policyPath, "utf8"));
    if (!isRecord(payload) || payload.version !== 1 || !Array.isArray(payload.rows)) {
      return { issues: [{ file: POLICY_PATH, message: "regex usage policy must contain version 1 and rows" }] };
    }
    const rows = payload.rows.filter(isPolicyRow);
    if (rows.length !== payload.rows.length) {
      return { issues: [{ file: POLICY_PATH, message: "regex usage policy rows must be objects" }] };
    }
    return { policy: { version: 1, rows }, issues: [] };
  } catch (error) {
    return {
      issues: [
        {
          file: POLICY_PATH,
          message: `cannot read regex usage policy: ${error instanceof Error ? error.message : String(error)}`,
        },
      ],
    };
  }
};

const sourcePosition = (sourceFile: ts.SourceFile, node: ts.Node): Pick<Candidate, "line" | "column"> => {
  const { line, character } = sourceFile.getLineAndCharacterOfPosition(node.getStart(sourceFile));
  return { line: line + 1, column: character + 1 };
};

const candidateKind = (node: ts.Node): CandidateKind | null => {
  if (ts.isRegularExpressionLiteral(node)) return "typescript-regex-literal";
  if (ts.isNewExpression(node) && ts.isIdentifier(node.expression) && node.expression.text === "RegExp") {
    return "typescript-regexp-constructor";
  }
  if (
    ts.isCallExpression(node) &&
    ts.isPropertyAccessExpression(node.expression) &&
    node.expression.name.text === "regex"
  ) {
    return "typescript-schema-regex";
  }
  return null;
};

const hasJustificationComment = (lines: string[], line: number): boolean =>
  [line, line - 1].some((candidateLine) => lines[candidateLine - 1]?.includes(JUSTIFIED_MARKER) ?? false);

const isSchemaRegexArgument = (node: ts.Node): boolean => {
  const parent = node.parent;
  return (
    ts.isCallExpression(parent) &&
    parent.arguments.includes(node as ts.Expression) &&
    candidateKind(parent) === "typescript-schema-regex"
  );
};

const collectFileCandidates = (rootDir: string, filePath: string): Candidate[] => {
  const source = fs.readFileSync(filePath, "utf8");
  const sourceFile = ts.createSourceFile(filePath, source, ts.ScriptTarget.Latest, true);
  const lines = source.split("\n");
  const file = path.relative(rootDir, filePath).split(path.sep).join("/");
  const candidates: Candidate[] = [];
  const visit = (node: ts.Node): void => {
    const kind = candidateKind(node);
    if (kind) {
      const position = sourcePosition(sourceFile, node);
      const justified =
        kind === "typescript-schema-regex" ||
        isSchemaRegexArgument(node) ||
        hasJustificationComment(lines, position.line);
      candidates.push({ file, ...position, kind, justified });
    }
    ts.forEachChild(node, visit);
  };
  ts.forEachChild(sourceFile, visit);
  return candidates;
};

const filesForScope = (rootDir: string, scope: Scope): string[] => {
  const roots =
    scope === "frontend"
      ? [path.join(rootDir, "frontend", "src")]
      : [path.join(rootDir, "scripts"), path.join(rootDir, "tests")];
  return collectRepositoryFiles(roots, {
    extensions: [".ts", ".tsx"],
    includeFile:
      scope === "frontend"
        ? // regex: justified - parses repository source for repository analysis or contract tooling
          (file) => !file.includes(`${path.sep}__tests__${path.sep}`) && !/\.test\.(ts|tsx)$/.test(file)
        : undefined,
  });
};

const validateCandidateCounts = (row: PolicyRow): Issue[] => {
  const counts = row.candidate_counts;
  const invalid =
    !isRecord(counts) ||
    Object.entries(counts).some(
      ([kind, count]) =>
        !KINDS.has(kind as CandidateKind) || typeof count !== "number" || count < 1 || !Number.isInteger(count),
    );
  return invalid ? [{ file: POLICY_PATH, message: `invalid TypeScript candidate_counts for ${row.id}` }] : [];
};

const validatePolicyRow = (row: PolicyRow, seen: Set<string>): Issue[] => {
  const required = [
    "id",
    "source_locator",
    "scope",
    "construct",
    "candidate_counts",
    "disposition",
    "owner",
    "source_of_truth",
    "generator",
    "consumer",
    "proof",
    "status",
    "introduced_by",
    "expiry_or_follow_up",
  ] as const;
  const missing = required.filter((field) => typeof row[field] !== "string" && field !== "candidate_counts");
  if (missing.length > 0) return [{ file: POLICY_PATH, message: `row is missing fields: ${missing.join(", ")}` }];
  const key = `${row.scope}:${row.source_locator}`;
  const issues = seen.has(key) ? [{ file: POLICY_PATH, message: `duplicate regex usage row: ${key}` }] : [];
  seen.add(key);
  if (row.scope !== "frontend" && row.scope !== "backend") {
    issues.push({ file: POLICY_PATH, message: `unknown scope for ${row.id}` });
  }
  return issues;
};

const validatePolicy = (rootDir: string, policy: Policy): Issue[] => {
  const seen = new Set<string>();
  const issues = policy.rows.flatMap((row) => [
    ...validatePolicyRow(row, seen),
    ...exceptionContractIssues(rootDir, row),
  ]);
  return issues.concat(
    policy.rows
      .filter((row) => row.scope === "frontend" && row.construct === "typescript-ast-candidate-set")
      .flatMap((row) => {
        const rowIssues = validateCandidateCounts(row);
        if (!DISPOSITIONS.has(row.disposition))
          rowIssues.push({ file: POLICY_PATH, message: `unknown disposition for ${row.id}` });
        if (row.disposition === "migration-pending" && ["none", "never"].includes(row.expiry_or_follow_up)) {
          rowIssues.push({ file: POLICY_PATH, message: `migration-pending row has no follow-up: ${row.id}` });
        }
        return rowIssues;
      }),
  );
};

const sameCounts = (actual: Record<string, number>, expected: Record<string, number>): boolean => {
  const sortCounts = (counts: Record<string, number>) =>
    Object.fromEntries(Object.entries(counts).sort(([left], [right]) => left.localeCompare(right)));
  return JSON.stringify(sortCounts(actual)) === JSON.stringify(sortCounts(expected));
};

const policyIssues = (scope: Scope, candidates: Candidate[], rows: PolicyRow[]): Issue[] => {
  const applicable = new Map(
    rows
      .filter((row) => row.scope === scope && row.construct === "typescript-ast-candidate-set")
      .map((row) => [row.source_locator, row]),
  );
  const actual = new Map<string, Record<string, number>>();
  const first = new Map<string, Candidate>();
  for (const candidate of candidates) {
    const counts = actual.get(candidate.file) ?? {};
    counts[candidate.kind] = (counts[candidate.kind] ?? 0) + 1;
    actual.set(candidate.file, counts);
    if (!first.has(candidate.file)) first.set(candidate.file, candidate);
  }
  const issues: Issue[] = [];
  for (const [file, counts] of actual) {
    const row = applicable.get(file);
    const location = first.get(file);
    if (!row) {
      issues.push({
        file,
        line: location?.line,
        column: location?.column,
        message: "regex candidate is not registered in config/policy/regex-usage.json",
      });
      continue;
    }
    if (!sameCounts(counts, row.candidate_counts)) {
      issues.push({
        file,
        line: location?.line,
        column: location?.column,
        message: `regex baseline drift for ${row.id}: expected ${JSON.stringify(row.candidate_counts)}, found ${JSON.stringify(counts)}`,
      });
      continue;
    }
    if (row.disposition === "migration-pending") {
      issues.push({
        file,
        line: location?.line,
        column: location?.column,
        severity: "warning",
        message: `regex candidate remains migration-pending (${row.expiry_or_follow_up})`,
      });
    }
  }
  for (const [file, row] of applicable) {
    if (!actual.has(file)) issues.push({ file, message: `stale regex usage row: ${row.id}` });
  }
  return issues;
};

export const runCheck = (rootDir = process.cwd(), scope: Scope = "frontend"): Issue[] => {
  const loaded = loadPolicy(rootDir);
  if (!loaded.policy) return loaded.issues;
  const issues = validatePolicy(rootDir, loaded.policy);
  if (issues.length > 0) return issues;
  const candidates = filesForScope(rootDir, scope).flatMap((file) => collectFileCandidates(rootDir, file));
  if (scope === "non-production") {
    return issues.concat(
      candidates
        .filter((candidate) => !candidate.justified)
        .map((candidate) => ({
          file: candidate.file,
          line: candidate.line,
          column: candidate.column,
          severity: "error" as const,
          message: `regex candidate in non-production code (${candidate.kind})`,
        })),
    );
  }
  return issues.concat(policyIssues(scope, candidates, loaded.policy.rows));
};

if (isCli(import.meta.url)) {
  void runCli(
    () => runCheck(process.cwd(), (process.argv[2] as Scope | undefined) ?? "frontend"),
    "Regex usage policy passed.",
  );
}
