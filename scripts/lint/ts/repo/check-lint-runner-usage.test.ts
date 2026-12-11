import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-lint-runner-usage";

describe("check-lint-runner-usage", () => {
  let testDir: string;
  let scriptsDir: string;

  const write = (name: string, content: string) => {
    const file = path.join(scriptsDir, name);
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, content);
  };

  beforeEach(() => {
    testDir = fs.mkdtempSync(path.join(os.tmpdir(), "test-lint-runner-"));
    scriptsDir = path.join(testDir, "scripts");
    fs.mkdirSync(scriptsDir, { recursive: true });
  });
  afterEach(() => fs.rmSync(testDir, { recursive: true, force: true }));

  it("passes when runCheck() imports lint-runner and has no console calls", () => {
    write(
      "check-foo.ts",
      `
import { isCli, runCli } from "../../../lib/lint-runner";
import type { Issue } from "../../../lib/lint-runner";

export const runCheck = (rootDir: string = process.cwd()): Issue[] => {
  return [];
};

if (isCli(import.meta.url)) {
  void runCli(runCheck, "All good.");
}
`,
    );
    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("flags runCheck() that does not import lint-runner", () => {
    write(
      "check-bar.ts",
      `
import { pathToFileURL } from "node:url";

export const runCheck = () => {
  return [];
};

if (pathToFileURL(process.argv[1]).href === import.meta.url) {
  const issues = runCheck();
  if (issues.length > 0) process.exit(1);
}
`,
    );
    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
    expect(issues[0].message).toContain("lint-runner");
  });

  it("flags console.error() inside runCheck()", () => {
    write(
      "check-baz.ts",
      `
import { isCli, runCli } from "../../../lib/lint-runner";
import type { Issue } from "../../../lib/lint-runner";

export const runCheck = (): Issue[] => {
  const issues: Issue[] = [];
  if (issues.length > 0) {
    console.error("violations found");
  }
  return issues;
};

if (isCli(import.meta.url)) {
  void runCli(runCheck, "ok");
}
`,
    );
    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
    expect(issues[0].message).toContain("console.error");
  });

  it("does not flag files without runCheck()", () => {
    write(
      "helper.ts",
      `
export const doSomething = () => {
  console.log("helper");
};
`,
    );
    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("does not scan test files", () => {
    write(
      "check-foo.test.ts",
      `
export const runCheck = () => [];
`,
    );
    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("ignores check-lint-runner-usage.ts itself", () => {
    write(
      "check-lint-runner-usage.ts",
      `
export const runCheck = () => {
  console.error("self");
  return [];
};
`,
    );
    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("ignores lib/lint-runner.ts itself", () => {
    write(
      "lib/lint-runner.ts",
      `
export const runCli = () => {};
export const runCheck = () => [];
`,
    );
    expect(runCheck(testDir)).toHaveLength(0);
  });
});
