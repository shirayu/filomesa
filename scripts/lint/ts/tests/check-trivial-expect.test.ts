import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-trivial-expect";

describe("check-trivial-expect", () => {
  let testDir: string;
  let fixtureDir: string;

  beforeEach(() => {
    testDir = fs.mkdtempSync(path.join(os.tmpdir(), "trivial-expect-"));
    fixtureDir = path.join(testDir, "frontend");
    fs.mkdirSync(fixtureDir, { recursive: true });
  });

  afterEach(() => {
    fs.rmSync(testDir, { recursive: true, force: true });
  });

  it("reports always-true expectations and honors a specific exemption", () => {
    fs.writeFileSync(
      path.join(fixtureDir, "sample.test.ts"),
      [
        "expect(true).toBe(true);",
        "expect(true).toBeTruthy();",
        "expect(true).toBe(true); // lint: allow-trivial-assert - fixture documents an inert assertion",
        "expect(value).toBe(true);",
      ].join("\n"),
    );

    const issues = runCheck(testDir);

    expect(issues.map(({ line, message }) => ({ line, message }))).toEqual([
      { line: 1, message: "test expectation is always true" },
      { line: 2, message: "test expectation is always true" },
    ]);
  });

  it("ignores ordinary source files", () => {
    fs.writeFileSync(path.join(fixtureDir, "sample.ts"), "expect(true).toBe(true);\n");

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("uses the production test-root inventory by default", () => {
    fs.writeFileSync(path.join(fixtureDir, "production.test.ts"), "expect(true).toBe(true);\n");

    expect(runCheck(testDir)).toMatchObject([
      { file: "frontend/production.test.ts", line: 1, message: "test expectation is always true" },
    ]);
  });
});
