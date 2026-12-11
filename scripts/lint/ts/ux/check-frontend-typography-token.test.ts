import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { isInvalidTypographyExemptionReason, runCheck } from "./check-frontend-typography-token";

describe("check-frontend-typography-token", () => {
  let testDir: string;
  let srcDir: string;

  const write = (name: string, content: string): void => {
    const filePath = path.join(srcDir, name);
    fs.mkdirSync(path.dirname(filePath), { recursive: true });
    fs.writeFileSync(filePath, content);
  };

  beforeEach(() => {
    testDir = fs.mkdtempSync(path.join(os.tmpdir(), "frontend-typography-token-"));
    srcDir = path.join(testDir, "frontend", "src");
    fs.mkdirSync(srcDir, { recursive: true });
  });

  afterEach(() => {
    fs.rmSync(testDir, { recursive: true, force: true });
  });

  it("allows text-body usage with no arbitrary sizes", () => {
    write(
      "Good.tsx",
      `
export const Good = () => <div className="text-body">Hello</div>;
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("flags an arbitrary font size at or above the body floor", () => {
    write(
      "Bad.tsx",
      `
export const Bad = () => <span className="text-[13px]">13</span>;
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
    expect(issues[0].message).toContain("text-[13px]");
  });

  it("allows arbitrary font sizes below the body floor", () => {
    write(
      "SmallIcon.tsx",
      `
export const SmallIcon = () => <span className="text-[10px]">i</span>;
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("allows an arbitrary size with a valid exemption comment", () => {
    write(
      "Exempt.tsx",
      `
export const Exempt = () => (
  // lint: typography-scale-exempt - status glyph sized to fit the fixed 5x5 icon slot
  <span className="text-[13px]">i</span>
);
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("flags an exemption comment with a weak reason", () => {
    write(
      "WeakExemption.tsx",
      `
export const WeakExemption = () => (
  // lint: typography-scale-exempt - todo
  <span className="text-[13px]">i</span>
);
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
    expect(issues[0].message).toContain("Invalid typography-scale exemption");
  });

  it("skips test files", () => {
    write(
      "Bad.test.tsx",
      `
export const Bad = () => <span className="text-[13px]">13</span>;
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("requires MessageBody.tsx to use text-body and not regress to text-sm", () => {
    fs.mkdirSync(path.join(srcDir, "features/chat/messages/components"), { recursive: true });
    fs.writeFileSync(
      path.join(srcDir, "features/chat/messages/components/MessageBody.tsx"),
      `
export const MessageBody = () => <div className="rounded-lg px-3 py-2 text-sm">x</div>;
`,
    );

    const issues = runCheck(testDir);
    expect(issues.some((issue) => issue.message.includes('must include "text-body"'))).toBe(true);
    expect(issues.some((issue) => issue.message.includes('must not include "text-sm"'))).toBe(true);
  });

  it("requires markdown.tsx to keep both text-body wrapper contracts", () => {
    fs.mkdirSync(path.join(srcDir, "components/ui"), { recursive: true });
    fs.writeFileSync(
      path.join(srcDir, "components/ui/markdown.tsx"),
      `
export const Markdown = () => <div className="text-sm break-words min-w-0" />;
`,
    );

    const issues = runCheck(testDir);
    expect(issues.some((issue) => issue.message.includes('"text-body break-words min-w-0"'))).toBe(true);
    expect(issues.some((issue) => issue.message.includes('"text-body whitespace-pre-wrap break-all"'))).toBe(true);
  });
});

describe("isInvalidTypographyExemptionReason", () => {
  it("rejects empty and placeholder reasons", () => {
    expect(isInvalidTypographyExemptionReason("")).toBe(true);
    expect(isInvalidTypographyExemptionReason("todo")).toBe(true);
    expect(isInvalidTypographyExemptionReason("TBD")).toBe(true);
  });

  it("accepts a concrete reason", () => {
    expect(isInvalidTypographyExemptionReason("status glyph sized to fit the fixed 5x5 icon slot")).toBe(false);
  });
});
