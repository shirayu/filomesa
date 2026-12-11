import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-test-tmpdir-usage";

describe("check-test-tmpdir-usage", () => {
  let testDir: string;
  let scriptsDir: string;

  const write = (name: string, content: string) => {
    const file = path.join(scriptsDir, name);
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, content);
  };

  beforeEach(() => {
    testDir = fs.mkdtempSync(path.join(os.tmpdir(), "test-tmpdir-usage-"));
    scriptsDir = path.join(testDir, "scripts");
    fs.mkdirSync(scriptsDir, { recursive: true });
  });
  afterEach(() => fs.rmSync(testDir, { recursive: true, force: true }));

  it("flags path.join(process.cwd(), ...) in a test file", () => {
    write(
      "check-foo.test.ts",
      `
import path from "node:path";
const testDir = path.join(process.cwd(), "test-tmp-foo");
`,
    );
    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
    expect(issues[0].message).toContain("os.tmpdir()");
    expect(issues[0].file).toContain("check-foo.test.ts");
  });

  it("does not flag path.join(process.cwd(), ...) in non-test files", () => {
    write(
      "check-foo.ts",
      `
import path from "node:path";
export const runCheck = (rootDir: string = process.cwd()) => [];
`,
    );
    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("does not flag os.tmpdir() usage", () => {
    write(
      "check-foo.test.ts",
      `
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
let testDir: string;
beforeEach(() => {
  testDir = fs.mkdtempSync(path.join(os.tmpdir(), "test-foo-"));
});
`,
    );
    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("reports correct line number", () => {
    write(
      "check-bar.test.ts",
      `import path from "node:path";
const testDir = path.join(process.cwd(), "test-tmp");
`,
    );
    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
    expect(issues[0].line).toBe(2);
  });
});
