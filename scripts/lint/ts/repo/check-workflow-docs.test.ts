import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { afterEach, describe, expect, it } from "vitest";
import {
  extractAllowedVarNamespaces,
  extractConstNumber,
  extractMarkdownTableRows,
  extractTemplateRoots,
  extractVocabularyLiterals,
  extractWorkflowTypes,
  runCheck,
} from "./check-workflow-docs";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const REPO_ROOT = path.resolve(__dirname, "../../../..");

describe("extractAllowedVarNamespaces", () => {
  it("extracts namespaces from executor source", () => {
    const src = `export const ALLOWED_VAR_NAMESPACES = ["event", "vars", "step_result", "inputs"] as const;`;
    expect(extractAllowedVarNamespaces(src)).toEqual(["event", "vars", "step_result", "inputs"]);
  });

  it("returns empty array when pattern is missing", () => {
    expect(extractAllowedVarNamespaces("const x = 1;")).toEqual([]);
  });
});

describe("extractWorkflowTypes", () => {
  it("resolves string values from the const array", () => {
    const src = `
      const WORKFLOW_TRIGGER_TYPE = {
        FOO: "trigger.chat.foo",
        BAR: "trigger.chat.bar",
      } as const;
      export const WORKFLOW_TRIGGER_TYPES = [
        WORKFLOW_TRIGGER_TYPE.FOO,
        WORKFLOW_TRIGGER_TYPE.BAR,
      ] as const;
    `;
    expect(extractWorkflowTypes(src, "WORKFLOW_TRIGGER_TYPES")).toEqual(["trigger.chat.foo", "trigger.chat.bar"]);
  });
});

describe("extractConstNumber", () => {
  it("extracts object properties and const assignments", () => {
    expect(extractConstNumber("SCHEMA_VERSION: 3,", "SCHEMA_VERSION")).toBe(3);
    expect(extractConstNumber("const WORKFLOW_SESSION_RUN_LIMIT = 50;", "WORKFLOW_SESSION_RUN_LIMIT")).toBe(50);
  });

  it("returns null when the constant is missing", () => {
    expect(extractConstNumber("const OTHER = 1;", "SCHEMA_VERSION")).toBeNull();
  });
});

describe("extractTemplateRoots", () => {
  it("valid template roots are extracted", () => {
    const roots = extractTemplateRoots("Use {{ event.foo }} and {{ vars.bar }}");
    expect(roots.map((r) => r.root)).toEqual(["event", "vars"]);
  });

  it("template inside code fence is included", () => {
    const content = '```json\n{ "value": "{{ step_result.x }}" }\n```';
    const roots = extractTemplateRoots(content);
    expect(roots.map((r) => r.root)).toContain("step_result");
  });
});

describe("extractMarkdownTableRows", () => {
  it("extracts table rows and skips separator rows", () => {
    const rows = extractMarkdownTableRows("| name | value |\n| --- | ---: |\n| `schema_version` | `4` |");
    expect(rows).toEqual([
      { cells: ["name", "value"], line: 1 },
      { cells: ["schema_version", "4"], line: 3 },
    ]);
  });
});

describe("extractVocabularyLiterals", () => {
  it("extracts backtick-quoted step and trigger literals", () => {
    const content = "Use `step.set.chat_params` or `trigger.chat.before_stream_start`";
    const vals = extractVocabularyLiterals(content);
    expect(vals.map((v) => v.value)).toEqual(["step.set.chat_params", "trigger.chat.before_stream_start"]);
  });

  it("wildcard expressions are ignored", () => {
    expect(extractVocabularyLiterals("`step.guard.*`")).toHaveLength(0);
  });

  it("placeholder expressions with angle brackets are ignored", () => {
    expect(extractVocabularyLiterals("`step.<domain>.<action>`")).toHaveLength(0);
  });
});

const writeFile = (root: string, relativePath: string, content: string): void => {
  const file = path.join(root, relativePath);
  fs.mkdirSync(path.dirname(file), { recursive: true });
  fs.writeFileSync(file, content);
};

const temporaryDirectories: string[] = [];

const createWorkflowDocsFixture = (overrides?: {
  executorSource?: string;
  contractsSource?: string;
  coreDefault?: string;
  whenMaxDepth?: string;
  includeSessionRunLimitRow?: boolean;
  includeCoreDoc?: boolean;
  extraWorkflowDoc?: { relativePath: string; content: string };
}): { root: string; workflowDocRoot: string } => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "workflow-docs-"));
  temporaryDirectories.push(root);
  writeFile(
    root,
    "frontend/src/features/chat/automation/executor.shared.ts",
    overrides?.executorSource ??
      `export const ALLOWED_VAR_NAMESPACES = ["event", "vars", "step_result", "inputs"] as const;`,
  );
  writeFile(root, "frontend/src/features/chat/automation/guards.ts", "const WORKFLOW_SESSION_RUN_LIMIT = 50;");
  writeFile(
    root,
    "frontend/src/types/workflow/contracts.gen.ts",
    overrides?.contractsSource ??
      `
      export const WORKFLOW_TRIGGER_TYPE = { CHAT_BEFORE_STREAM_START: "trigger.chat.before_stream_start" } as const;
      export const WORKFLOW_TRIGGER_TYPES = [WORKFLOW_TRIGGER_TYPE.CHAT_BEFORE_STREAM_START] as const;
      export const WORKFLOW_STEP_TYPE = { SET_CHAT_PARAMS: "step.set.chat_params" } as const;
      export const WORKFLOW_STEP_TYPES = [WORKFLOW_STEP_TYPE.SET_CHAT_PARAMS] as const;
      export const WORKFLOW_DEFAULTS = { SCHEMA_VERSION: 4, EXECUTION_PRIORITY: 100 } as const;
      export const WHEN_VALIDATION_LIMITS = { MAX_DEPTH: 8, MAX_NODE_COUNT: 128, MAX_LOGICAL_OPERANDS: 16 } as const;
    `,
  );
  if (overrides?.includeCoreDoc !== false) {
    writeFile(
      root,
      "docs/workflow/json-contract/core.md",
      `
| field | type | required | default | constraints |
| --- | --- | --- | --- | --- |
| \`schema_version\` | \`int\` | yes | \`${overrides?.coreDefault ?? "4"}\` | only \`4\` is supported |
| \`execution_priority\` | \`int\` | no | \`100\` | lower executes first |

Prose numbers such as schema_version 999 are not table contract cells.
    `,
    );
  }
  writeFile(
    root,
    "docs/workflow/execution-and-state.md",
    `
| limit | value |
| --- | --- |
| max depth | ${overrides?.whenMaxDepth ?? "8"} |
| max node count | 128 |
| max logical operands (\`and\`/\`or\`) | 16 |

| limit | value |
| --- | --- |
${overrides?.includeSessionRunLimitRow === false ? "" : "| session run limit | 50 |"}
    `,
  );
  if (overrides?.extraWorkflowDoc) {
    writeFile(
      root,
      path.join("docs/workflow", overrides.extraWorkflowDoc.relativePath),
      overrides.extraWorkflowDoc.content,
    );
  }
  return { root, workflowDocRoot: path.join(root, "docs/workflow") };
};

afterEach(() => {
  for (const directory of temporaryDirectories.splice(0)) {
    fs.rmSync(directory, { recursive: true, force: true });
  }
});

describe("runCheck", () => {
  it("throws when contract file is missing", () => {
    expect(() => runCheck("/nonexistent/root")).toThrow();
  });

  it("passes when workflow numeric constants match table cells and ignores prose numbers", () => {
    const fixture = createWorkflowDocsFixture();
    expect(runCheck(fixture.root, { workflowDocRoot: fixture.workflowDocRoot })).toHaveLength(0);
  });

  it("reports workflow numeric constant drift in table cells", () => {
    const fixture = createWorkflowDocsFixture({ whenMaxDepth: "9" });
    const issues = runCheck(fixture.root, { workflowDocRoot: fixture.workflowDocRoot });
    expect(issues).toEqual(
      expect.arrayContaining([
        expect.objectContaining({
          message: 'Workflow numeric constant drift for when max depth: docs has "9", expected 8.',
        }),
      ]),
    );
  });

  it("reports missing workflow numeric constant table cells", () => {
    const fixture = createWorkflowDocsFixture({ includeSessionRunLimitRow: false });
    const issues = runCheck(fixture.root, { workflowDocRoot: fixture.workflowDocRoot });
    expect(issues).toEqual(
      expect.arrayContaining([
        expect.objectContaining({
          message: "Missing workflow numeric constant table cell for session run limit.",
        }),
      ]),
    );
  });

  it("reports invalid template namespaces while ignoring markdown comments", () => {
    const fixture = createWorkflowDocsFixture({
      extraWorkflowDoc: {
        relativePath: "invalid-template.md",
        content: "Use {{ unknown.value }} here.\n<!-- {{ ignored.value }} -->\n",
      },
    });

    const issues = runCheck(fixture.root, { workflowDocRoot: fixture.workflowDocRoot });

    expect(issues).toEqual(
      expect.arrayContaining([
        expect.objectContaining({
          message: expect.stringContaining('Invalid template namespace "{{ unknown... }}"'),
        }),
      ]),
    );
    expect(issues).not.toEqual(
      expect.arrayContaining([
        expect.objectContaining({
          message: expect.stringContaining("ignored"),
        }),
      ]),
    );
  });

  it("reports unknown workflow vocabulary literals", () => {
    const fixture = createWorkflowDocsFixture({
      extraWorkflowDoc: {
        relativePath: "invalid-vocabulary.md",
        content: "Use `step.unknown.action` and `trigger.unknown.action`.\n",
      },
    });

    const issues = runCheck(fixture.root, { workflowDocRoot: fixture.workflowDocRoot });

    expect(issues.filter((issue) => issue.message.includes("Unknown workflow vocabulary"))).toHaveLength(2);
  });

  it("throws when workflow SoT constants cannot be extracted", () => {
    const missingNamespaces = createWorkflowDocsFixture({ executorSource: "export const OTHER = [] as const;" });
    expect(() => runCheck(missingNamespaces.root, { workflowDocRoot: missingNamespaces.workflowDocRoot })).toThrow(
      // regex: justified - asserts a stable source or runtime contract in a test
      /ALLOWED_VAR_NAMESPACES/,
    );

    const missingTypes = createWorkflowDocsFixture({
      contractsSource: `
        export const WORKFLOW_TRIGGER_TYPES = [] as const;
        export const WORKFLOW_STEP_TYPES = [] as const;
        export const WORKFLOW_DEFAULTS = { SCHEMA_VERSION: 3, EXECUTION_PRIORITY: 100 } as const;
        export const WHEN_VALIDATION_LIMITS = { MAX_DEPTH: 8, MAX_NODE_COUNT: 128, MAX_LOGICAL_OPERANDS: 16 } as const;
      `,
    });
    expect(() => runCheck(missingTypes.root, { workflowDocRoot: missingTypes.workflowDocRoot })).toThrow(
      // regex: justified - asserts a stable source or runtime contract in a test
      /WORKFLOW_TRIGGER_TYPES or WORKFLOW_STEP_TYPES/,
    );
  });

  it("reports missing workflow numeric constant doc files", () => {
    const fixture = createWorkflowDocsFixture({ includeCoreDoc: false });
    const issues = runCheck(fixture.root, { workflowDocRoot: fixture.workflowDocRoot });

    expect(issues).toEqual(
      expect.arrayContaining([
        expect.objectContaining({
          message: "Workflow numeric constant doc file is missing: json-contract/core.md",
        }),
      ]),
    );
  });

  it("passes with no issues on current docs/workflow/", () => {
    const issues = runCheck(REPO_ROOT, { workflowDocRoot: path.join(REPO_ROOT, "docs/workflow") });
    expect(issues).toHaveLength(0);
  });
});
