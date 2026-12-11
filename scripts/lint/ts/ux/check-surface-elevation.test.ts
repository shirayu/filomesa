import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-surface-elevation";

describe("check-surface-elevation", () => {
  let testDir: string;
  let srcDir: string;

  const write = (name: string, content: string): void => {
    const filePath = path.join(srcDir, name);
    fs.mkdirSync(path.dirname(filePath), { recursive: true });
    fs.writeFileSync(filePath, content);
  };

  beforeEach(() => {
    testDir = fs.mkdtempSync(path.join(os.tmpdir(), "surface-elevation-"));
    srcDir = path.join(testDir, "frontend", "src");
    fs.mkdirSync(srcDir, { recursive: true });
  });

  afterEach(() => {
    fs.rmSync(testDir, { recursive: true, force: true });
  });

  it("rejects raw black, gray, and arbitrary border classes", () => {
    write("Bad.tsx", '<div className="border-black border-gray-700 dark:border-gray-800 border-[color:var(--bad)]" />');

    const issues = runCheck(testDir);

    expect(issues).toHaveLength(4);
    expect(issues[0].message).toContain("semantic border token");
  });

  it.each([
    ["direct width", '"border"', 1],
    ["directional width", '"border-b"', 1],
    ["numeric width", '"border-2"', 1],
    ["style-only utility", '"border-dashed"', 0],
    ["non-visible utilities", '"border-0 border-b-0 border-none"', 0],
    ["semantic color", '"border border-border/60"', 0],
    ["status color", '"border border-destructive"', 0],
    ["contextual color", '"border border-current/20"', 0],
    ["transparent color", '"border border-transparent"', 0],
    [
      "conditional default color",
      String.raw`\`border border-border \${isError ? "border-destructive" : "border-border"}\``,
      0,
    ],
    [
      "conditional missing default color",
      String.raw`\`border \${isError ? "border-destructive" : "border-border"}\``,
      1,
    ],
    ["arbitrary selector scope", '"[&_tr]:border-b [&_tr]:border-border"', 0],
    ["arbitrary selector missing scope", '"[&_tr]:border-b border-border"', 1],
    ["directional numeric width with color", '"border-t-2 border-t-border"', 0],
  ])("keeps the positive-width border contract for %s", (_name, classExpression, expectedIssues) => {
    write(
      "BorderContract.tsx",
      `const isError = true; export const Example = () => <div className={${classExpression}} />;`,
    );

    expect(runCheck(testDir)).toHaveLength(expectedIssues);
  });

  it("protects the shared popover elevation contract", () => {
    const popoverPath = path.join(srcDir, "components", "ui", "popover.tsx");
    fs.mkdirSync(path.dirname(popoverPath), { recursive: true });
    fs.writeFileSync(popoverPath, 'const classes = "bg-popover shadow-md";');

    const issues = runCheck(testDir);

    expect(issues.map((issue) => issue.message)).toEqual([
      expect.stringContaining('must include "border border-border/60"'),
      expect.stringContaining('must include "shadow-lg"'),
    ]);
  });
});
