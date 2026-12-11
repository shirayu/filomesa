import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-regex-usage";

describe("check-regex-usage", () => {
  let rootDir: string;
  let sourceDir: string;

  beforeEach(() => {
    rootDir = fs.mkdtempSync(path.join(os.tmpdir(), "regex-usage-"));
    sourceDir = path.join(rootDir, "frontend", "src");
    fs.mkdirSync(sourceDir, { recursive: true });
  });

  afterEach(() => fs.rmSync(rootDir, { recursive: true, force: true }));

  const writePolicy = (
    candidateCounts: Record<string, number>,
    disposition = "migration-pending",
    overrides: Partial<{
      source_locator: string;
      owner: string;
      source_of_truth: string;
      generator: string;
    }> = {},
  ) => {
    const policyPath = path.join(rootDir, "config", "policy");
    fs.mkdirSync(policyPath, { recursive: true });
    const proofPath = path.join(rootDir, "tests", "unit", "scripts", "regex-usage-proof.ts");
    if (disposition.endsWith("exception")) {
      fs.mkdirSync(path.dirname(proofPath), { recursive: true });
      fs.writeFileSync(proofPath, "export const proof = true;\n");
    }
    const sourceLocator = overrides.source_locator ?? "frontend/src/sample.ts";
    fs.writeFileSync(
      path.join(policyPath, "regex-usage.json"),
      JSON.stringify({
        version: 1,
        rows: [
          {
            id: "fixture.frontend",
            source_locator: sourceLocator,
            scope: "frontend",
            construct: "typescript-ast-candidate-set",
            candidate_counts: candidateCounts,
            disposition,
            owner: overrides.owner ?? "fixture-owner",
            source_of_truth: overrides.source_of_truth ?? "fixture-source",
            generator: overrides.generator ?? "none",
            consumer: "fixture-consumer",
            proof: disposition.endsWith("exception") ? "tests/unit/scripts/regex-usage-proof.ts" : "fixture-test",
            status: "active",
            introduced_by: "01-01",
            expiry_or_follow_up: "01-03",
          },
        ],
      }),
    );
  };

  it("detects literals, RegExp constructors, and schema regex calls", () => {
    fs.writeFileSync(
      path.join(sourceDir, "sample.ts"),
      `
// /ignored/ is a comment and "new RegExp('ignored')" is a string.
const literal = /actual/u;
const constructor = new RegExp("actual");
const schema = stringSchema.regex(/schema/);
`,
    );
    writePolicy({
      "typescript-regex-literal": 2,
      "typescript-regexp-constructor": 1,
      "typescript-schema-regex": 1,
    });

    const issues = runCheck(rootDir);

    expect(issues.filter((issue) => issue.severity === "warning")).toHaveLength(1);
  });

  it("rejects an unregistered production file", () => {
    fs.writeFileSync(path.join(sourceDir, "sample.ts"), "const value = /actual/;\n");
    writePolicy({});

    const issues = runCheck(rootDir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("baseline drift");
  });

  it("reports non-production candidates as errors", () => {
    const scriptsDir = path.join(rootDir, "scripts");
    fs.mkdirSync(scriptsDir, { recursive: true });
    fs.writeFileSync(path.join(scriptsDir, "sample.ts"), "const value = /report/;\n");
    writePolicy({});

    const issues = runCheck(rootDir, "non-production");

    expect(issues).toHaveLength(1);
    expect(issues[0]?.severity).toBe("error");
  });

  it("does not report non-production schema regex calls", () => {
    const scriptsDir = path.join(rootDir, "scripts");
    fs.mkdirSync(scriptsDir, { recursive: true });
    fs.writeFileSync(path.join(scriptsDir, "sample.ts"), "const schema = stringSchema.regex(/schema/);\n");
    writePolicy({});

    expect(runCheck(rootDir, "non-production")).toHaveLength(0);
  });

  it("does not report non-production regex marked justified", () => {
    const scriptsDir = path.join(rootDir, "scripts");
    fs.mkdirSync(scriptsDir, { recursive: true });
    fs.writeFileSync(
      path.join(scriptsDir, "sample.ts"),
      "// regex: justified - matches a stable CLI output format\nconst value = /report/;\n",
    );
    writePolicy({});

    expect(runCheck(rootDir, "non-production")).toHaveLength(0);
  });

  it("does not report a registered exception", () => {
    const sourceLocator = "frontend/src/features/chat/automation/sample.ts";
    const sourcePath = path.join(rootDir, sourceLocator);
    fs.mkdirSync(path.dirname(sourcePath), { recursive: true });
    fs.writeFileSync(sourcePath, "const value = /public-contract/;\n");
    writePolicy({ "typescript-regex-literal": 1 }, "public-contract-exception", {
      source_locator: sourceLocator,
      owner: "workflow-runtime",
      source_of_truth: sourceLocator,
      generator: "workflow type generator",
    });

    expect(runCheck(rootDir)).toHaveLength(0);
  });

  it("rejects an exception whose owner does not match its source contract", () => {
    const sourceLocator = "frontend/src/features/chat/automation/sample.ts";
    const sourcePath = path.join(rootDir, sourceLocator);
    fs.mkdirSync(path.dirname(sourcePath), { recursive: true });
    fs.writeFileSync(sourcePath, "const value = /public-contract/;\n");
    writePolicy({ "typescript-regex-literal": 1 }, "public-contract-exception", {
      source_locator: sourceLocator,
      owner: "unreviewed-owner",
      source_of_truth: sourceLocator,
      generator: "workflow type generator",
    });

    expect(runCheck(rootDir).some((issue) => issue.message.includes("source contract"))).toBe(true);
  });

  it("rejects a stale production row", () => {
    writePolicy({ "typescript-regex-literal": 1 });

    const issues = runCheck(rootDir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("stale");
  });

  it("returns a structured issue for malformed policy counts", () => {
    fs.writeFileSync(path.join(sourceDir, "sample.ts"), "const value = /actual/;\n");
    writePolicy({ "typescript-regex-literal": 1 });
    const policyPath = path.join(rootDir, "config", "policy", "regex-usage.json");
    const policy = JSON.parse(fs.readFileSync(policyPath, "utf8"));
    policy.rows[0].candidate_counts["typescript-regex-literal"] = "1";
    fs.writeFileSync(policyPath, JSON.stringify(policy));

    const issues = runCheck(rootDir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("invalid TypeScript candidate_counts");
  });
});
