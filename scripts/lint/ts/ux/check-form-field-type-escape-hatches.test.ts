import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-form-field-type-escape-hatches";

describe("check-form-field-type-escape-hatches", () => {
  let testDir: string;
  let testSrcDir: string;

  beforeEach(() => {
    testDir = fs.mkdtempSync(path.join(os.tmpdir(), "test-form-field-type-"));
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

  it("passes for a string literal type", () => {
    write("a.tsx", `<FormField control={control} name="timeout" type="number" label="Timeout" />`);
    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("passes for unrelated components with a type prop", () => {
    write("a.tsx", "<Input type={dynamicType} />");
    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("errors when type is a computed/dynamic expression", () => {
    write("a.tsx", `<FormField control={control} name="timeout" type={dynamicType} label="Timeout" />`);
    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
    expect(issues[0].message).toContain("string literal");
  });

  it("errors when type is cast with 'as'", () => {
    write("a.tsx", `<FormField control={control} name="timeout" type={"text" as "number"} label="Timeout" />`);
    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
  });

  it("errors when @ts-expect-error is used directly above a FormField", () => {
    write(
      "a.tsx",
      `
// @ts-expect-error type mismatch suppressed
<FormField control={control} name="timeout" type="text" label="Timeout" />
`,
    );
    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
    expect(issues[0].message).toContain("suppresses");
  });

  it("errors when @ts-ignore is used directly above a FormField", () => {
    write(
      "a.tsx",
      `
// @ts-ignore
<FormField control={control} name="timeout" type="text" label="Timeout" />
`,
    );
    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
  });

  it("does not flag @ts-expect-error unrelated to FormField", () => {
    write(
      "a.tsx",
      `
// @ts-expect-error some other reason
const x = 1;
<FormField control={control} name="timeout" type="number" label="Timeout" />
`,
    );
    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("skips .test.tsx files", () => {
    write("a.test.tsx", `<FormField control={control} name="timeout" type={dynamicType} label="Timeout" />`);
    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("skips generated api type files", () => {
    write("types/api/foo.tsx", `<FormField control={control} name="timeout" type={dynamicType} label="Timeout" />`);
    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("skips the form-field.tsx implementation file itself", () => {
    write(
      "components/ui/form-field.tsx",
      "<Input {...field} type={type} onChange={(e) => field.onChange(Number(e.target.value))} />",
    );
    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("reports violations across multiple files", () => {
    write("a.tsx", `<FormField control={control} name="a" type={dynamicType} label="A" />`);
    write("b.tsx", `<FormField control={control} name="b" type={dynamicType} label="B" />`);
    expect(runCheck(testDir)).toHaveLength(2);
  });

  it("includes correct file, line, and column in issue", () => {
    write("a.tsx", `<FormField control={control} name="timeout" type={dynamicType} label="Timeout" />`);
    const issues = runCheck(testDir);
    expect(issues[0].file).toContain("a.tsx");
    expect(issues[0].line).toBe(1);
  });
});
