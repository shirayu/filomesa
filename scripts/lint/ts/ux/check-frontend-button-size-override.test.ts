import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { isInvalidButtonSizeExemptionReason, runCheck } from "./check-frontend-button-size-override";

describe("check-frontend-button-size-override", () => {
  let testDir: string;
  let srcDir: string;

  const write = (name: string, content: string): void => {
    const filePath = path.join(srcDir, name);
    fs.mkdirSync(path.dirname(filePath), { recursive: true });
    fs.writeFileSync(filePath, content);
  };

  beforeEach(() => {
    testDir = fs.mkdtempSync(path.join(os.tmpdir(), "frontend-button-size-override-"));
    srcDir = path.join(testDir, "frontend", "src");
    fs.mkdirSync(srcDir, { recursive: true });
  });

  afterEach(() => {
    fs.rmSync(testDir, { recursive: true, force: true });
  });

  it("allows a Button using only the size variant", () => {
    write(
      "Good.tsx",
      `
export const Good = () => (
  <Button variant="ghost" size="icon-sm" aria-label="close">
    <X />
  </Button>
);
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("flags a Button className overriding its size with h-N w-N", () => {
    write(
      "Bad.tsx",
      `
export const Bad = () => (
  <Button variant="ghost" size="icon" className="h-7 w-7">
    <X />
  </Button>
);
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
    expect(issues[0].message).toContain("h-7 w-7");
  });

  it("flags a Button className overriding its size with size-N", () => {
    write(
      "BadSizeUtility.tsx",
      `
export const BadSizeUtility = () => (
  <Button variant="outline" size="icon" className="touch-target size-11">
    <Plus />
  </Button>
);
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
    expect(issues[0].message).toContain("size-11");
  });

  it("allows a responsive md: shrink pairing", () => {
    write(
      "Responsive.tsx",
      `
export const Responsive = () => (
  <Button variant="ghost" size="icon" className="touch-target h-7 w-7 md:h-6 md:w-6">
    <X />
  </Button>
);
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("flags a className override inside a cn() call across multiple lines", () => {
    write(
      "MultilineClassName.tsx",
      `
export const MultilineClassName = () => (
  <Button
    variant="ghost"
    size="icon"
    className={cn(
      "h-6 w-6",
      isActive && "bg-info",
    )}
  >
    <X />
  </Button>
);
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
    expect(issues[0].message).toContain("h-6 w-6");
  });

  it("allows a leading-comment exemption with a stable reason", () => {
    write(
      "Exempt.tsx",
      `
export const Exempt = () => (
  // lint: button-size-exempt - round overlay badge sized to the thumbnail corner
  <Button variant="secondary" size="icon" className="absolute h-5 w-5 rounded-full">
    <X />
  </Button>
);
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("allows a JSX sibling comment exemption with a stable reason", () => {
    write(
      "JsxSiblingExempt.tsx",
      `
export const JsxSiblingExempt = () => (
  <div>
    {/* lint: button-size-exempt - round overlay badge sized to the thumbnail corner */}
    <Button variant="secondary" size="icon" className="absolute h-5 w-5 rounded-full">
      <X />
    </Button>
  </div>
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
  // lint: button-size-exempt - todo
  <Button variant="ghost" size="icon" className="h-6 w-6">
    <X />
  </Button>
);
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
    expect(issues[0].message).toContain("Invalid button-size exemption");
  });

  it("skips the Button component's own definition file", () => {
    write(
      "components/ui/button.tsx",
      `
export const Button = ({ className }) => (
  <button className={cn(buttonVariants(), "h-9 w-9", className)} />
);
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("skips test files", () => {
    write(
      "Bad.test.tsx",
      `
export const Bad = () => (
  <Button variant="ghost" size="icon" className="h-7 w-7">
    <X />
  </Button>
);
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });
});

describe("isInvalidButtonSizeExemptionReason", () => {
  it("rejects empty and placeholder reasons", () => {
    expect(isInvalidButtonSizeExemptionReason("")).toBe(true);
    expect(isInvalidButtonSizeExemptionReason("todo")).toBe(true);
    expect(isInvalidButtonSizeExemptionReason("TBD")).toBe(true);
  });

  it("accepts a concrete reason", () => {
    expect(isInvalidButtonSizeExemptionReason("round overlay badge sized to the thumbnail corner")).toBe(false);
  });
});
