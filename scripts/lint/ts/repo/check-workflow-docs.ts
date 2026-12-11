import fs from "node:fs";
import path from "node:path";
import type { Issue } from "../../../lib/lint-runner";
import { isCli, runCli } from "../../../lib/lint-runner";
import { collectRepositoryFiles } from "../../../lib/repository-files";

export const extractAllowedVarNamespaces = (source: string): string[] => {
  // regex: justified - parses repository source for repository analysis or contract tooling
  const match = source.match(/ALLOWED_VAR_NAMESPACES\s*=\s*\[([^\]]+)\]/);
  if (!match) return [];
  return match[1]
    .split(",")
    .map((s) =>
      s
        .trim()
        // regex: justified - parses repository source for repository analysis or contract tooling
        .replace(/^["']|["']$/g, "")
        // regex: justified - parses repository source for repository analysis or contract tooling
        .replace(/\s+as\s+const$/, "")
        .trim(),
    )
    .filter(Boolean);
};

export const extractWorkflowTypes = (source: string, arrayName: string): string[] => {
  // regex: justified - parses repository source for repository analysis or contract tooling
  const arrayMatch = source.match(new RegExp(`${arrayName}\\s*=\\s*\\[([\\s\\S]*?)\\]\\s*as\\s*const`));
  if (!arrayMatch) return [];
  const body = arrayMatch[1];
  // regex: justified - parses repository source for repository analysis or contract tooling
  return [...body.matchAll(/WORKFLOW_(?:TRIGGER|STEP)_TYPE\.(\w+)/g)]
    .map((m) => {
      const key = m[1];
      // regex: justified - parses repository source for repository analysis or contract tooling
      const constMatch = source.match(new RegExp(`\\b${key}\\s*:\\s*"([^"]+)"`));
      return constMatch ? constMatch[1] : null;
    })
    .filter((v): v is string => v !== null);
};

export const extractConstNumber = (source: string, constantName: string): number | null => {
  // regex: justified - parses repository source for repository analysis or contract tooling
  const match = source.match(new RegExp(`\\b${constantName}\\s*[:=]\\s*(\\d+)\\b`));
  return match ? Number.parseInt(match[1], 10) : null;
};

export const extractTemplateRoots = (content: string): Array<{ root: string; col: number; line: number }> => {
  const lines = content.split("\n");
  // regex: justified - parses repository source for repository analysis or contract tooling
  return [...content.matchAll(/\{\{\s*([\w.]+)/g)].flatMap((match) => {
    const before = content.slice(0, match.index);
    const lineNum = before.split("\n").length;
    const lineStart = content.lastIndexOf("\n", match.index) + 1;
    const col = match.index - lineStart + 1;
    const root = match[1].split(".")[0];
    const lineText = lines[lineNum - 1] ?? "";
    if (lineText.trim().startsWith("<!--")) return [];
    return [{ root, col, line: lineNum }];
  });
};

export const extractVocabularyLiterals = (content: string): Array<{ value: string; col: number; line: number }> => {
  // match backtick-quoted step.* or trigger.* with exactly 3 segments (step.domain.action)
  // regex: justified - parses repository source for repository analysis or contract tooling
  return [...content.matchAll(/`((?:step|trigger)\.[a-z_]+\.[a-z_]+)`/g)].flatMap((match) => {
    const value = match[1];
    // skip wildcards and placeholder patterns like step.<domain>.<action>
    if (value.includes("<") || value.endsWith(".*")) return [];
    const before = content.slice(0, match.index);
    const lineNum = before.split("\n").length;
    const lineStart = content.lastIndexOf("\n", match.index) + 1;
    const col = match.index - lineStart + 1;
    return [{ value, col, line: lineNum }];
  });
};

type MarkdownTableRow = {
  cells: string[];
  line: number;
};

// regex: justified - parses repository source for repository analysis or contract tooling
const stripMarkdownCell = (value: string): string => value.trim().replace(/^`|`$/g, "").trim();

export const extractMarkdownTableRows = (content: string): MarkdownTableRow[] =>
  content.split("\n").flatMap((line, index) => {
    const trimmed = line.trim();
    if (!trimmed.startsWith("|") || !trimmed.endsWith("|")) return [];
    const cells = trimmed.slice(1, -1).split("|").map(stripMarkdownCell);
    // regex: justified - parses repository source for repository analysis or contract tooling
    if (cells.every((cell) => /^:?-{3,}:?$/.test(cell))) return [];
    return [{ cells, line: index + 1 }];
  });

const findTableCell = (
  content: string,
  rowLabel: string,
  columnIndex: number,
): { value: string; line: number } | null => {
  for (const row of extractMarkdownTableRows(content)) {
    if (row.cells[0] === rowLabel) {
      const value = row.cells[columnIndex];
      return value === undefined ? null : { value, line: row.line };
    }
  }
  return null;
};

const checkTemplateNamespaces = (files: string[], allowedNamespaces: string[], rootDir: string): Issue[] => {
  const issues: Issue[] = [];
  for (const file of files) {
    const content = fs.readFileSync(file, "utf8");
    for (const { root, line, col } of extractTemplateRoots(content)) {
      if (!allowedNamespaces.includes(root)) {
        issues.push({
          file: path.relative(rootDir, file),
          line,
          column: col,
          message: `Invalid template namespace "{{ ${root}... }}". Allowed: ${allowedNamespaces.join(", ")}`,
        });
      }
    }
  }
  return issues;
};

const checkVocabularyLiterals = (
  files: string[],
  triggerTypes: string[],
  stepTypes: string[],
  rootDir: string,
): Issue[] => {
  const issues: Issue[] = [];
  const allTypes = new Set([...triggerTypes, ...stepTypes]);
  for (const file of files) {
    const content = fs.readFileSync(file, "utf8");
    for (const { value, line, col } of extractVocabularyLiterals(content)) {
      if (!allTypes.has(value)) {
        issues.push({
          file: path.relative(rootDir, file),
          line,
          column: col,
          message: `Unknown workflow vocabulary "${value}". Not found in WORKFLOW_TRIGGER_TYPES or WORKFLOW_STEP_TYPES.`,
        });
      }
    }
  }
  return issues;
};

type WorkflowNumericConstants = {
  schemaVersion: number;
  executionPriority: number;
  whenMaxDepth: number;
  whenMaxNodeCount: number;
  whenMaxLogicalOperands: number;
  sessionRunLimit: number;
};

type PartialWorkflowNumericConstants = {
  [Key in keyof WorkflowNumericConstants]: number | null;
};

const isWorkflowNumericConstants = (value: PartialWorkflowNumericConstants): value is WorkflowNumericConstants =>
  Object.values(value).every((entry): entry is number => typeof entry === "number");

const extractWorkflowNumericConstants = (
  contractsSource: string,
  guardsSource: string,
  contractsPath: string,
  guardsPath: string,
): WorkflowNumericConstants => {
  const constants = {
    schemaVersion: extractConstNumber(contractsSource, "SCHEMA_VERSION"),
    executionPriority: extractConstNumber(contractsSource, "EXECUTION_PRIORITY"),
    whenMaxDepth: extractConstNumber(contractsSource, "MAX_DEPTH"),
    whenMaxNodeCount: extractConstNumber(contractsSource, "MAX_NODE_COUNT"),
    whenMaxLogicalOperands: extractConstNumber(contractsSource, "MAX_LOGICAL_OPERANDS"),
    sessionRunLimit: extractConstNumber(guardsSource, "WORKFLOW_SESSION_RUN_LIMIT"),
  } satisfies PartialWorkflowNumericConstants;
  const missing = Object.entries(constants)
    .filter(([, value]) => value === null)
    .map(([key]) => key);
  if (missing.length > 0) {
    throw new Error(
      `Failed to extract workflow numeric constants (${missing.join(", ")}) from ${contractsPath} and ${guardsPath}`,
    );
  }
  if (!isWorkflowNumericConstants(constants)) {
    throw new Error(`Failed to extract workflow numeric constants from ${contractsPath} and ${guardsPath}`);
  }
  return constants;
};

const checkWorkflowNumericConstants = (
  docDir: string,
  constants: WorkflowNumericConstants,
  rootDir: string,
): Issue[] => {
  const expectations = [
    {
      relativePath: "json-contract/core.md",
      rowLabel: "schema_version",
      columnIndex: 3,
      expected: constants.schemaVersion,
      label: "schema_version default",
    },
    {
      relativePath: "json-contract/core.md",
      rowLabel: "execution_priority",
      columnIndex: 3,
      expected: constants.executionPriority,
      label: "execution_priority default",
    },
    {
      relativePath: "execution-and-state.md",
      rowLabel: "max depth",
      columnIndex: 1,
      expected: constants.whenMaxDepth,
      label: "when max depth",
    },
    {
      relativePath: "execution-and-state.md",
      rowLabel: "max node count",
      columnIndex: 1,
      expected: constants.whenMaxNodeCount,
      label: "when max node count",
    },
    {
      relativePath: "execution-and-state.md",
      rowLabel: "max logical operands (`and`/`or`)",
      columnIndex: 1,
      expected: constants.whenMaxLogicalOperands,
      label: "when max logical operands",
    },
    {
      relativePath: "execution-and-state.md",
      rowLabel: "session run limit",
      columnIndex: 1,
      expected: constants.sessionRunLimit,
      label: "session run limit",
    },
  ];

  const issues: Issue[] = [];
  const contentByPath = new Map<string, string>();
  for (const expectation of expectations) {
    const file = path.join(docDir, expectation.relativePath);
    if (!contentByPath.has(file)) {
      if (!fs.existsSync(file)) {
        issues.push({
          file: path.relative(rootDir, file),
          message: `Workflow numeric constant doc file is missing: ${expectation.relativePath}`,
        });
        continue;
      }
      contentByPath.set(file, fs.readFileSync(file, "utf8"));
    }
    const content = contentByPath.get(file);
    if (content === undefined) continue;
    const actual = findTableCell(content, expectation.rowLabel, expectation.columnIndex);
    if (!actual) {
      issues.push({
        file: path.relative(rootDir, file),
        message: `Missing workflow numeric constant table cell for ${expectation.label}.`,
      });
      continue;
    }
    const actualNumber = Number.parseInt(actual.value, 10);
    if (!Number.isInteger(actualNumber) || actualNumber !== expectation.expected) {
      issues.push({
        file: path.relative(rootDir, file),
        line: actual.line,
        message: `Workflow numeric constant drift for ${expectation.label}: docs has "${actual.value}", expected ${expectation.expected}.`,
      });
    }
  }
  return issues;
};

type CheckWorkflowDocsOptions = {
  workflowDocRoot: string;
};

export const runCheck = (rootDir: string = process.cwd(), options?: CheckWorkflowDocsOptions): Issue[] => {
  if (!options) {
    throw new Error("workflowDocRoot option is required");
  }
  const executorPath = path.join(rootDir, "frontend/src/features/chat/automation/executor.shared.ts");
  const guardsPath = path.join(rootDir, "frontend/src/features/chat/automation/guards.ts");
  const contractsPath = path.join(rootDir, "frontend/src/types/workflow/contracts.gen.ts");
  const docDir = options.workflowDocRoot;

  if (!fs.existsSync(executorPath)) {
    throw new Error(`SoT file not found: ${executorPath}`);
  }
  if (!fs.existsSync(guardsPath)) {
    throw new Error(`SoT file not found: ${guardsPath}`);
  }
  if (!fs.existsSync(contractsPath)) {
    throw new Error(`Generated contract file not found: ${contractsPath}`);
  }
  if (!fs.existsSync(docDir)) {
    throw new Error(`Workflow doc directory not found: ${docDir}`);
  }

  const executorSource = fs.readFileSync(executorPath, "utf8");
  const guardsSource = fs.readFileSync(guardsPath, "utf8");
  const contractsSource = fs.readFileSync(contractsPath, "utf8");

  const allowedNamespaces = extractAllowedVarNamespaces(executorSource);
  if (allowedNamespaces.length === 0) {
    throw new Error(`Failed to extract ALLOWED_VAR_NAMESPACES from ${executorPath}`);
  }

  const triggerTypes = extractWorkflowTypes(contractsSource, "WORKFLOW_TRIGGER_TYPES");
  const stepTypes = extractWorkflowTypes(contractsSource, "WORKFLOW_STEP_TYPES");
  if (triggerTypes.length === 0 || stepTypes.length === 0) {
    throw new Error(`Failed to extract WORKFLOW_TRIGGER_TYPES or WORKFLOW_STEP_TYPES from ${contractsPath}`);
  }

  const numericConstants = extractWorkflowNumericConstants(contractsSource, guardsSource, contractsPath, guardsPath);
  const files = collectRepositoryFiles([docDir], { extensions: [".md"] });

  return [
    ...checkTemplateNamespaces(files, allowedNamespaces, rootDir),
    ...checkVocabularyLiterals(files, triggerTypes, stepTypes, rootDir),
    ...checkWorkflowNumericConstants(docDir, numericConstants, rootDir),
  ];
};

const parseArgs = (args: string[]): CheckWorkflowDocsOptions => {
  let workflowDocRoot: string | undefined;
  for (let i = 0; i < args.length; i += 1) {
    if (args[i] !== "--workflow-doc-root") {
      throw new Error(`Unknown argument: ${args[i]}`);
    }
    const value = args[i + 1];
    if (!value) {
      throw new Error("--workflow-doc-root requires a value");
    }
    workflowDocRoot = path.resolve(value);
    i += 1;
  }
  if (!workflowDocRoot) {
    throw new Error("--workflow-doc-root is required");
  }
  return { workflowDocRoot };
};

if (isCli(import.meta.url)) {
  void runCli(() => runCheck(process.cwd(), parseArgs(process.argv.slice(2))), "Workflow doc contracts check passed.");
}
