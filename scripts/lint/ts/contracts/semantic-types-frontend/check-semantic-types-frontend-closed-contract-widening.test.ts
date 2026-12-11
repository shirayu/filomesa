import fs from "node:fs";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { checkFrontendUsage } from "./check-semantic-types-frontend";
import { setupTestRoot, teardownTestRoot } from "./test-helpers";

const CONTRACT_SOURCE = [
  'export const SOURCE_CONTRACT = { A: "a", B: "b" } as const;',
  "export type SourceContract = (typeof SOURCE_CONTRACT)[keyof typeof SOURCE_CONTRACT];",
].join("\n");

const writeContractModule = (root: string): void => {
  fs.mkdirSync(path.join(root, "frontend/src/types/api"), { recursive: true });
  fs.writeFileSync(path.join(root, "frontend/src/types/api/contracts.gen.ts"), CONTRACT_SOURCE);
};

const writeCcwConfig = (root: string, config: unknown): void => {
  fs.mkdirSync(path.join(root, "config/policy"), { recursive: true });
  fs.writeFileSync(path.join(root, "config/policy/closed-contract-widening.json"), JSON.stringify(config));
};

const BASE_CONFIG = {
  schema_version: 1,
  diagnostic_codes: { CCW000: "closed contract widened to a raw primitive target" },
  boundaries: [] satisfies unknown[],
  exemption_reasons: { minimum_length: 12, forbidden_terms: ["todo", "temporary"] },
};

describe("checkFrontendUsage: closed contract widening decision phase", () => {
  let root: string;

  beforeEach(() => {
    root = setupTestRoot();
  });

  afterEach(() => {
    teardownTestRoot(root);
  });

  it("emits CCW000 with the widening expression's file/line/column identity", () => {
    writeContractModule(root);
    writeCcwConfig(root, BASE_CONFIG);
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        'import type { SourceContract } from "./types/api/contracts.gen";',
        "declare const selected: SourceContract;",
        "const value: string = selected;",
        "void value;",
      ].join("\n"),
    );

    expect(checkFrontendUsage(root)).toEqual([
      {
        file: expect.stringContaining("frontend/src/sample.ts"),
        line: 3,
        column: 23,
        message: "CCW000: closed contract widened to a raw primitive target",
      },
    ]);
  });

  it("uses the validated CCW000 diagnostic text from the CCW config", () => {
    writeContractModule(root);
    writeCcwConfig(root, {
      ...BASE_CONFIG,
      diagnostic_codes: { CCW000: "configured sentinel diagnostic" },
    });
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        'import type { SourceContract } from "./types/api/contracts.gen";',
        "declare const selected: SourceContract;",
        "const value: string = selected;",
        "void value;",
      ].join("\n"),
    );

    expect(checkFrontendUsage(root).map((issue) => issue.message)).toEqual(["CCW000: configured sentinel diagnostic"]);
  });

  it("does not emit CCW000 when the target already contains the source contract", () => {
    writeContractModule(root);
    writeCcwConfig(root, BASE_CONFIG);
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        'import type { SourceContract } from "./types/api/contracts.gen";',
        "declare const selected: SourceContract;",
        "const value: SourceContract = selected;",
        "void value;",
      ].join("\n"),
    );

    expect(checkFrontendUsage(root)).toEqual([]);
  });

  it("suppresses an otherwise-emitted CCW000 for a registered exact boundary", () => {
    writeContractModule(root);
    writeCcwConfig(root, {
      ...BASE_CONFIG,
      boundaries: [
        {
          kind: "function_parameter",
          source_file: "frontend/src/sample.ts",
          declaration_name: "accept",
          parameter_name: "registered",
          reason: "serialization accepts a raw role value",
        },
      ],
    });
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        'import type { SourceContract } from "./types/api/contracts.gen";',
        "declare const selected: SourceContract;",
        "declare function accept(registered: string): void;",
        "accept(selected);",
      ].join("\n"),
    );

    expect(checkFrontendUsage(root)).toEqual([]);
  });

  it("suppresses an otherwise-emitted CCW000 for a valid closed-contract-boundary-exempt tag", () => {
    writeContractModule(root);
    writeCcwConfig(root, BASE_CONFIG);
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        'import type { SourceContract } from "./types/api/contracts.gen";',
        "declare const selected: SourceContract;",
        "// lint:closed-contract-boundary-exempt - legacy serialization boundary, tracked in TICKET-1",
        "const value: string = selected;",
        "void value;",
      ].join("\n"),
    );

    expect(checkFrontendUsage(root)).toEqual([]);
  });

  it("reports an unused closed-contract-boundary-exempt tag when no issue would be emitted", () => {
    writeContractModule(root);
    writeCcwConfig(root, BASE_CONFIG);
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        'import type { SourceContract } from "./types/api/contracts.gen";',
        "declare const selected: SourceContract;",
        "// lint:closed-contract-boundary-exempt - legacy serialization boundary, tracked in TICKET-1",
        "const value: SourceContract = selected;",
        "void value;",
      ].join("\n"),
    );

    expect(checkFrontendUsage(root).map((issue) => issue.message)).toEqual([
      expect.stringContaining("CCW001: exemption is unused or misplaced"),
    ]);
  });

  it("reports an unused closed-contract-boundary-exempt tag with a placeholder reason", () => {
    writeContractModule(root);
    writeCcwConfig(root, BASE_CONFIG);
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        'import type { SourceContract } from "./types/api/contracts.gen";',
        "declare const selected: SourceContract;",
        "// lint:closed-contract-boundary-exempt - todo",
        "const value: string = selected;",
        "void value;",
      ].join("\n"),
    );

    expect(checkFrontendUsage(root).map((issue) => issue.message)).toEqual([
      "CCW000: closed contract widened to a raw primitive target",
      expect.stringContaining("CCW001: reason is missing, too short, or contains a forbidden term"),
    ]);
  });

  it("does not let a typed-target primitive-type-exempt tag suppress CCW000", () => {
    writeContractModule(root);
    writeCcwConfig(root, BASE_CONFIG);
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        'import type { SourceContract } from "./types/api/contracts.gen";',
        "declare const selected: SourceContract;",
        "// lint:primitive-type-exempt - legacy serialization boundary, tracked in TICKET-1",
        "const value: string = selected;",
        "void value;",
      ].join("\n"),
    );

    expect(checkFrontendUsage(root).map((issue) => issue.message)).toEqual([
      "CCW000: closed contract widened to a raw primitive target",
      expect.stringContaining("SEMTYP004:"),
    ]);
  });

  it("keeps a valid closed-contract-boundary-exempt tag unused when placed on a typed (non-widening) target", () => {
    writeContractModule(root);
    writeCcwConfig(root, BASE_CONFIG);
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        'import type { SourceContract } from "./types/api/contracts.gen";',
        "declare const selected: SourceContract;",
        "// lint:closed-contract-boundary-exempt - legacy serialization boundary, tracked in TICKET-1",
        "const value: SourceContract = selected;",
        "void value;",
      ].join("\n"),
    );

    expect(checkFrontendUsage(root).map((issue) => issue.message)).toEqual([
      expect.stringContaining("CCW001: exemption is unused or misplaced"),
    ]);
  });

  it("fails closed and does not emit CCW000 when the boundary registry has a stale selector", () => {
    writeContractModule(root);
    writeCcwConfig(root, {
      ...BASE_CONFIG,
      boundaries: [
        {
          kind: "function_parameter",
          source_file: "frontend/src/sample.ts",
          declaration_name: "missingFunction",
          parameter_name: "missingParameter",
          reason: "stale selector for fail-closed regression",
        },
      ],
    });
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        'import type { SourceContract } from "./types/api/contracts.gen";',
        "declare const selected: SourceContract;",
        "const value: string = selected;",
        "void value;",
      ].join("\n"),
    );

    expect(checkFrontendUsage(root)).toEqual([]);
  });

  it("fails closed and does not emit CCW000 when the config is otherwise invalid", () => {
    writeContractModule(root);
    writeCcwConfig(root, { ...BASE_CONFIG, schema_version: 2 });
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        'import type { SourceContract } from "./types/api/contracts.gen";',
        "declare const selected: SourceContract;",
        "const value: string = selected;",
        "void value;",
      ].join("\n"),
    );

    expect(checkFrontendUsage(root)).toEqual([]);
  });

  it("keeps the CCW exemption tag independent from the semantic-types exemption budget", () => {
    writeContractModule(root);
    writeCcwConfig(root, BASE_CONFIG);
    const policyPath = path.join(root, "config/policy/semantic-types.json");
    const policy = JSON.parse(fs.readFileSync(policyPath, "utf8")) satisfies Record<string, unknown>;
    policy.frontend_exemption_budget = { max_total: 0, by_reason: {} };
    fs.writeFileSync(policyPath, JSON.stringify(policy));
    fs.writeFileSync(
      path.join(root, "frontend/src/sample.ts"),
      [
        'import type { SourceContract } from "./types/api/contracts.gen";',
        "declare const selected: SourceContract;",
        "// lint:closed-contract-boundary-exempt - legacy serialization boundary, tracked in TICKET-1",
        "const value: string = selected;",
        "void value;",
      ].join("\n"),
    );

    expect(checkFrontendUsage(root)).toEqual([]);
  });
});
