import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { identityFor } from "../../../packages/test_quality/assertion_inventory";
import { runCheck } from "./check-assertion-inventory";

const INVENTORY_PATH = "config/lint/assertion-quality-inventory.json";

type FixtureRow = {
  row_id: string;
  rule: string;
  path: string;
  test_identity: string;
  disposition: string;
  disposition_owner: string;
  proof: string;
  promotion_eligible: boolean;
};

const fixtureRow = (overrides: Partial<FixtureRow> = {}): FixtureRow => ({
  row_id: "trivial-assert:ts|frontend/sample.test.ts|outer > inner",
  rule: "trivial-assert:ts",
  path: "frontend/sample.test.ts",
  test_identity: "outer > inner",
  disposition: "source_assignment",
  disposition_owner: "owner-task",
  proof: "reviewed proof",
  promotion_eligible: false,
  ...overrides,
});

const writeInventory = (root: string, rows: FixtureRow[]): void => {
  fs.mkdirSync(path.join(root, "config", "lint"), { recursive: true });
  fs.writeFileSync(
    path.join(root, INVENTORY_PATH),
    JSON.stringify({ version: 1, inventory_id: "assertion-quality-production-inventory", rows }),
  );
};

const writeTrivialTestFile = (root: string): void => {
  fs.mkdirSync(path.join(root, "frontend"), { recursive: true });
  fs.writeFileSync(
    path.join(root, "frontend", "sample.test.ts"),
    ['describe("outer", () => {', '  it("inner", () => {', "    expect(true).toBe(true);", "  });", "});"].join("\n"),
  );
};

describe("check-assertion-inventory", () => {
  let root: string;

  beforeEach(() => {
    root = fs.mkdtempSync(path.join(os.tmpdir(), "assertion-inventory-"));
  });

  afterEach(() => {
    fs.rmSync(root, { recursive: true, force: true });
  });

  it("stays silent when an open row matches and a closed row stays absent", () => {
    writeTrivialTestFile(root);
    fs.writeFileSync(path.join(root, "frontend", "quiet.test.ts"), "expect(value).toBe(1);\n");
    writeInventory(root, [
      fixtureRow(),
      fixtureRow({
        row_id: "trivial-assert:ts|frontend/quiet.test.ts|outer > repaired",
        test_identity: "outer > repaired",
        disposition: "observable_contract_test",
        promotion_eligible: true,
      }),
    ]);

    expect(runCheck(root, INVENTORY_PATH)).toEqual([]);
  });

  it("fails an untriaged finding", () => {
    writeTrivialTestFile(root);
    writeInventory(root, []);

    const issues = runCheck(root, INVENTORY_PATH);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("untriaged trivial-assert:ts finding");
    expect(issues[0]?.file).toBe("frontend/sample.test.ts");
  });

  it("fails a stale source assignment whose finding disappeared", () => {
    fs.mkdirSync(path.join(root, "frontend"), { recursive: true });
    fs.writeFileSync(path.join(root, "frontend", "sample.test.ts"), "expect(value).toBe(1);\n");
    writeInventory(root, [fixtureRow()]);

    const issues = runCheck(root, INVENTORY_PATH);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("stale source assignment");
    expect(issues[0]?.file).toBe(INVENTORY_PATH);
  });

  it("fails a closed row whose finding came back", () => {
    writeTrivialTestFile(root);
    writeInventory(root, [fixtureRow({ disposition: "reasoned_exemption", promotion_eligible: true })]);

    const issues = runCheck(root, INVENTORY_PATH);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("is reported again");
    expect(issues[0]?.file).toBe("frontend/sample.test.ts");
  });

  it("fails when the inventory is missing", () => {
    const issues = runCheck(root, INVENTORY_PATH);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toBe("assertion quality inventory is missing");
  });

  it("identifies findings by the enclosing describe and test titles", () => {
    writeTrivialTestFile(root);

    const identity = identityFor(root, {
      file: "frontend/sample.test.ts",
      line: 3,
      column: 5,
      message: "test expectation is always true",
    });

    expect(identity).toBe("outer > inner");
  });
});
