import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-toplevel-spyon";

describe("check-toplevel-spyon", () => {
  let testDir: string;
  let testSrcDir: string;

  beforeEach(() => {
    testDir = fs.mkdtempSync(path.join(os.tmpdir(), "test-spyon-"));
    testSrcDir = path.join(testDir, "frontend", "src");
    fs.mkdirSync(testSrcDir, { recursive: true });
  });

  afterEach(() => {
    fs.rmSync(testDir, { recursive: true, force: true });
  });

  const writeTest = (name: string, content: string) => {
    const file = path.join(testSrcDir, name);
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, content);
  };

  it("detects top-level vi.spyOn assignment", () => {
    writeTest(
      "foo.test.ts",
      `
const spy = vi.spyOn(console, "error").mockImplementation(() => {});

describe("suite", () => {
  it("test", () => {});
});
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
    expect(issues[0].message).toContain("beforeEach");
  });

  it("detects top-level vi.spyOn expression statement", () => {
    writeTest(
      "bar.test.tsx",
      `
vi.spyOn(window, "alert");

describe("suite", () => {
  it("test", () => {});
});
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
  });

  it("detects bare spyOn at top level", () => {
    writeTest(
      "baz.test.ts",
      `
const s = spyOn(console, "warn");

describe("suite", () => {
  it("test", () => {});
});
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
  });

  it("does not flag vi.spyOn inside beforeEach", () => {
    writeTest(
      "ok.test.ts",
      `
describe("suite", () => {
  beforeEach(() => {
    vi.spyOn(console, "error").mockImplementation(() => {});
  });

  it("test", () => {});
});
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(0);
  });

  it("does not flag vi.spyOn inside it/test", () => {
    writeTest(
      "ok2.test.ts",
      `
it("test", () => {
  const s = vi.spyOn(console, "warn");
});
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(0);
  });

  it("suppresses violation with ignore comment on preceding line", () => {
    writeTest(
      "suppressed.test.ts",
      `
// lint-ignore: top-level-spyon
const spy = vi.spyOn(console, "error").mockImplementation(() => {});

describe("suite", () => {
  it("test", () => {});
});
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(0);
  });

  it("does not scan non-test files", () => {
    writeTest(
      "helper.ts",
      `
const spy = vi.spyOn(console, "error");
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(0);
  });

  it("detects multiple violations across files", () => {
    writeTest(
      "a.test.ts",
      `
const s1 = vi.spyOn(console, "error");
`,
    );
    writeTest(
      "b.test.ts",
      `
const s2 = vi.spyOn(console, "warn");
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(2);
  });
});
