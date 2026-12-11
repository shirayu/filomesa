import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-test-mkdtemp-cleanup";

describe("check-test-mkdtemp-cleanup", () => {
  let testDir: string;
  let scriptsDir: string;

  const write = (name: string, content: string): void => {
    const file = path.join(scriptsDir, name);
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, content);
  };

  beforeEach(() => {
    testDir = fs.mkdtempSync(path.join(os.tmpdir(), "test-mkdtemp-cleanup-"));
    scriptsDir = path.join(testDir, "scripts");
    fs.mkdirSync(scriptsDir, { recursive: true });
  });

  afterEach(() => {
    fs.rmSync(testDir, { recursive: true, force: true });
  });

  it("allows direct recursive cleanup of the created directory", () => {
    write(
      "check-foo.test.ts",
      `
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
let testDir: string;
beforeEach(() => {
  testDir = fs.mkdtempSync(path.join(os.tmpdir(), "foo-"));
});
afterEach(() => {
  fs.rmSync(testDir, { recursive: true, force: true });
});
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("allows cleanup through a tracked directory collection", () => {
    write(
      "check-foo.test.ts",
      `
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
const directories: string[] = [];
const writeFixture = () => {
  const rootDir = fs.mkdtempSync(path.join(os.tmpdir(), "foo-"));
  directories.push(rootDir);
  return rootDir;
};
afterEach(() => {
  for (const directory of directories) {
    fs.rmSync(directory, { recursive: true, force: true });
  }
});
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("flags a created directory without recursive cleanup", () => {
    write(
      "check-foo.test.ts",
      `
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
const writeFixture = () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "foo-"));
  return root;
};
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
    expect(issues[0].message).toContain("recursive");
  });

  it("flags mkdtemp used only as a parent directory for a child file", () => {
    write(
      "check-foo.test.ts",
      `
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
const file = path.join(fs.mkdtempSync(path.join(os.tmpdir(), "foo-")), "openapi.json");
afterEach(() => {
  fs.rmSync(file, { force: true });
});
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
    expect(issues[0].message).toContain("store the temporary directory");
  });

  it("ignores fixture source strings", () => {
    write(
      "check-foo.test.ts",
      `
const source = 'const root = fs.mkdtempSync(path.join(os.tmpdir(), "foo-"));';
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });
});
