import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-draggable-media-img";

describe("check-draggable-media-img", () => {
  let testDir: string;
  let testSrcDir: string;

  beforeEach(() => {
    testDir = fs.mkdtempSync(path.join(os.tmpdir(), "test-draggable-media-img-"));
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

  it("errors when <img> has no draggable attribute", () => {
    write("a.tsx", `<img src={item.display_url} alt="" />`);
    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
    expect(issues[0].message).toContain("draggable");
  });

  it("passes when draggable={false} is set", () => {
    write("a.tsx", `<img src={item.display_url} alt="" draggable={false} />`);
    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("passes when draggable={true} is explicitly set", () => {
    write("a.tsx", `<img src={item.display_url} alt="" draggable={true} />`);
    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("detects violation in JSX opening element (non-self-closing)", () => {
    write("a.tsx", "<img src={item.display_url}></img>");
    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
  });

  it("ignores non-img elements", () => {
    write("a.tsx", `<Image src={item.display_url} alt="" />`);
    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("skips .test.tsx files", () => {
    write("a.test.tsx", `<img src={item.display_url} alt="" />`);
    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("reports violations across multiple files", () => {
    write("a.tsx", `<img src={a} alt="" />`);
    write("b.tsx", `<img src={b} alt="" />`);
    expect(runCheck(testDir)).toHaveLength(2);
  });

  it("includes correct file, line, and column in issue", () => {
    write("a.tsx", `<img src={item.display_url} alt="" />`);
    const issues = runCheck(testDir);
    expect(issues[0].file).toContain("a.tsx");
    expect(issues[0].line).toBe(1);
    expect(issues[0].column).toBe(1);
  });
});
