import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-semantic-widening-expected-failure-boundary";

describe("check-semantic-widening-expected-failure-boundary", () => {
  let rootDir: string;
  let contractsDir: string;

  beforeEach(() => {
    rootDir = fs.mkdtempSync(path.join(os.tmpdir(), "semantic-widening-boundary-"));
    contractsDir = path.join(rootDir, "scripts", "lint", "ts", "contracts");
    fs.mkdirSync(contractsDir, { recursive: true });
  });

  afterEach(() => {
    fs.rmSync(rootDir, { recursive: true, force: true });
  });

  const write = (name: string, source: string): void => {
    fs.writeFileSync(path.join(contractsDir, name), source);
  };

  it("allows expected-failure callbacks that only compare debug summary output", () => {
    write(
      "widening-positive.test.ts",
      `
        it.fails("candidate", () => {
          const actual = actualWideningSummary(selectedExpression, { checker: fixture.checker });
          expectWideningSummary(actual, { kind: "none" });
        });
      `,
    );

    expect(runCheck(rootDir)).toHaveLength(0);
  });

  it("reports fixture selectors inside expected-failure callbacks", () => {
    write(
      "widening-positive.test.ts",
      `
        it.fails("candidate", () => {
          const expression = expressionByText(fixture.sourceFile, "source");
          const actual = actualWideningSummary(expression, { checker: fixture.checker });
          expectWideningSummary(actual, { kind: "none" });
        });
      `,
    );

    const issues = runCheck(rootDir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("selectors");
  });

  it("reports direct expect assertions inside expected-failure callbacks", () => {
    write(
      "widening-negative.test.ts",
      `
        it.fails("rejected", () => {
          const actual = actualWideningSummary(selectedExpression, { checker: fixture.checker });
          expect(actual).toEqual({ kind: "none" });
        });
      `,
    );

    const issues = runCheck(rootDir);

    expect(issues).toHaveLength(2);
    expect(issues.map((issue) => issue.message).join("\\n")).toContain("direct expect()");
  });

  it("ignores non-widening test files", () => {
    write(
      "other-contract.test.ts",
      `
        it.fails("unrelated", () => {
          expressionByText(sourceFile, "source");
        });
      `,
    );

    expect(runCheck(rootDir)).toHaveLength(0);
  });
});
