import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-persistent-positioning";

describe("check-persistent-positioning", () => {
  let testDir: string;
  let testSrcDir: string;

  beforeEach(() => {
    testDir = fs.mkdtempSync(path.join(os.tmpdir(), "persistent-positioning-"));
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

  it("fails on ad hoc sticky classes in feature code", () => {
    write("features/example/Panel.tsx", 'export const Panel = () => <div className="sticky top-0" />;');

    const issues = runCheck(testDir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("Persistent positioning");
  });

  it("fails on ad hoc fixed classes in feature code", () => {
    write("features/example/Overlay.tsx", 'export const Overlay = () => <div className="fixed inset-0" />;');

    expect(runCheck(testDir)).toHaveLength(1);
  });

  it("allows shared layout tokens to own persistent positioning", () => {
    write("components/layout/layout-tokens.ts", 'export const LAYOUT = { header: "sticky top-0" };');

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("allows approved overlay primitives to own fixed positioning", () => {
    write("components/ui/dialog.tsx", 'export const Dialog = () => <div className="fixed inset-0" />;');

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("ignores test files", () => {
    write("features/example/Panel.test.tsx", 'expect(document.querySelector(".sticky.top-0")).toBeTruthy();');

    expect(runCheck(testDir)).toHaveLength(0);
  });
});
