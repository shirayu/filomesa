import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-autocomplete-input";

describe("check-autocomplete-input", () => {
  let testDir: string;
  let testSrcDir: string;

  beforeEach(() => {
    testDir = fs.mkdtempSync(path.join(os.tmpdir(), "test-autocomplete-"));
    testSrcDir = path.join(testDir, "frontend", "src");
    fs.mkdirSync(testSrcDir, { recursive: true });
  });

  afterEach(() => {
    fs.rmSync(testDir, { recursive: true, force: true });
  });

  const write = (name: string, content: string) => {
    const file = path.join(testSrcDir, name);
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, content);
  };

  it("passes when type=password has autoComplete=current-password", () => {
    write("a.tsx", `<Input type="password" autoComplete="current-password" />`);
    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("passes when type=password has autoComplete=new-password", () => {
    write("a.tsx", `<Input type="password" autoComplete="new-password" />`);
    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("passes when type=password has autoComplete=off", () => {
    write("a.tsx", `<Input type="password" autoComplete="off" />`);
    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("errors when type=password has no autoComplete", () => {
    write("a.tsx", `<Input type="password" />`);
    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
    expect(issues[0].message).toContain('type="password"');
    expect(issues[0].message).toContain("current-password");
  });

  it("passes when type=email has autoComplete=email", () => {
    write("a.tsx", `<Input type="email" autoComplete="email" />`);
    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("passes when type=email has autoComplete=off", () => {
    write("a.tsx", `<Input type="email" autoComplete="off" />`);
    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("errors when type=email has no autoComplete", () => {
    write("a.tsx", `<Input type="email" />`);
    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
    expect(issues[0].message).toContain('type="email"');
    expect(issues[0].message).toContain("autoComplete");
  });

  it("errors on wrapper component FormField with type=password", () => {
    write("a.tsx", `<FormField type="password" />`);
    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
    expect(issues[0].message).toContain("FormField");
  });

  it("passes when wrapper component has autoComplete", () => {
    write("a.tsx", `<FormField type="password" autoComplete="new-password" />`);
    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("passes for type=text", () => {
    write("a.tsx", `<Input type="text" />`);
    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("passes for type=number", () => {
    write("a.tsx", `<Input type="number" />`);
    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("skips .test.tsx files", () => {
    write("a.test.tsx", `<Input type="password" />`);
    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("reports all violations in a single file", () => {
    write(
      "a.tsx",
      `
<Input type="password" />
<Input type="email" />
`,
    );
    expect(runCheck(testDir)).toHaveLength(2);
  });

  it("reports violations across multiple files", () => {
    write("a.tsx", `<Input type="password" />`);
    write("b.tsx", `<Input type="email" />`);
    expect(runCheck(testDir)).toHaveLength(2);
  });

  it("skips generated api type files", () => {
    write("types/api/foo.tsx", `<Input type="password" />`);
    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("detects violation in JSX opening element (non-self-closing)", () => {
    write("a.tsx", `<Input type="password">foo</Input>`);
    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
  });

  it("includes correct file, line, and column in issue", () => {
    write("a.tsx", `<Input type="password" />`);
    const issues = runCheck(testDir);
    expect(issues[0].file).toContain("a.tsx");
    expect(issues[0].line).toBe(1);
    expect(issues[0].column).toBe(1);
  });
});
