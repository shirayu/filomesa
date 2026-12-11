import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { isInvalidFocusVisibleExemptionReason, runCheck } from "./check-focus-visible-ring";

describe("check-focus-visible-ring", () => {
  let testDir: string;
  let srcDir: string;

  const write = (name: string, content: string): void => {
    const filePath = path.join(srcDir, name);
    fs.mkdirSync(path.dirname(filePath), { recursive: true });
    fs.writeFileSync(filePath, content);
  };

  beforeEach(() => {
    testDir = fs.mkdtempSync(path.join(os.tmpdir(), "focus-visible-ring-"));
    srcDir = path.join(testDir, "frontend", "src");
    fs.mkdirSync(srcDir, { recursive: true });
  });

  afterEach(() => {
    fs.rmSync(testDir, { recursive: true, force: true });
  });

  it("allows focus-visible:ring-*", () => {
    write(
      "Good.tsx",
      `
export const Good = () => (
  <button className="focus:outline-none focus-visible:ring-2 focus-visible:ring-ring">Close</button>
);
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("flags a bare focus:ring-2", () => {
    write(
      "Bad.tsx",
      `
export const Bad = () => <button className="focus:outline-none focus:ring-2 focus:ring-ring">Close</button>;
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
    expect(issues[0].message).toContain("focus:ring-2");
  });

  it("flags a bare focus:ring inside a template literal across cn()", () => {
    write(
      "TemplateLiteral.tsx",
      `
export const TemplateLiteral = () => (
  <button
    className={cn(\`base focus:ring-2 focus:ring-ring\`, isActive && "bg-info")}
  >
    Close
  </button>
);
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
    expect(issues[0].message).toContain("focus:ring-2");
  });

  it("allows a leading-comment exemption with a stable reason", () => {
    write(
      "Exempt.tsx",
      `
export const Exempt = () => (
  // lint: focus-visible-exempt - legacy widget pending a design pass
  <button className="focus:ring-2 focus:ring-ring">Close</button>
);
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("flags an exemption comment with a weak reason", () => {
    write(
      "WeakExempt.tsx",
      `
export const WeakExempt = () => (
  // lint: focus-visible-exempt - todo
  <button className="focus:ring-2 focus:ring-ring">Close</button>
);
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
    expect(issues[0].message).toContain("Invalid focus-visible exemption");
  });

  it("ignores test files", () => {
    write(
      "Sample.test.tsx",
      `
export const Bad = () => <button className="focus:ring-2 focus:ring-ring">Close</button>;
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  describe("isInvalidFocusVisibleExemptionReason", () => {
    it("rejects empty and weak reasons", () => {
      expect(isInvalidFocusVisibleExemptionReason("")).toBe(true);
      expect(isInvalidFocusVisibleExemptionReason("todo")).toBe(true);
    });

    it("accepts a stable reason", () => {
      expect(isInvalidFocusVisibleExemptionReason("legacy widget pending a design pass")).toBe(false);
    });
  });
});
