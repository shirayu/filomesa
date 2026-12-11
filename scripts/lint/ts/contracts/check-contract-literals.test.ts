import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-contract-literals";

const tempDirs: string[] = [];

const createTempProject = () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "contract-literals-"));
  const frontendSrc = path.join(dir, "frontend", "src");
  fs.mkdirSync(frontendSrc, { recursive: true });
  tempDirs.push(dir);
  return { dir, frontendSrc };
};

describe("check-contract-literals", () => {
  afterEach(() => {
    for (const dir of tempDirs) {
      fs.rmSync(dir, { recursive: true, force: true });
    }
    tempDirs.length = 0;
  });

  it("fails when contract literal exists without annotation", () => {
    const { dir, frontendSrc } = createTempProject();
    fs.writeFileSync(
      path.join(frontendSrc, "bad.ts"),
      `
export const trigger = "trigger.chat.before_stream_start";
      `,
      "utf8",
    );

    const issues = runCheck(dir);
    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("lint: contract-literal-ok");
  });

  it("does not accept file-level contract-source annotation", () => {
    const { dir, frontendSrc } = createTempProject();
    fs.writeFileSync(
      path.join(frontendSrc, "bad.ts"),
      `
// contract-source: backend workflow contract
export const trigger = "trigger.chat.before_stream_start";
      `,
      "utf8",
    );

    const issues = runCheck(dir);
    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("lint: contract-literal-ok");
  });

  it("passes when contract literal has preceding line annotation", () => {
    const { dir, frontendSrc } = createTempProject();
    fs.writeFileSync(
      path.join(frontendSrc, "ok.ts"),
      `
// lint: contract-literal-ok - external compatibility token
export const trigger = "trigger.chat.before_stream_start";
      `,
      "utf8",
    );

    const issues = runCheck(dir);
    expect(issues).toHaveLength(0);
  });

  it("passes when contract literal has same-line annotation", () => {
    const { dir, frontendSrc } = createTempProject();
    fs.writeFileSync(
      path.join(frontendSrc, "ok.ts"),
      `
export const trigger = "trigger.chat.before_stream_start"; // lint: contract-literal-ok - external compatibility token
      `,
      "utf8",
    );

    const issues = runCheck(dir);
    expect(issues).toHaveLength(0);
  });

  it("fails for error code literals without annotation", () => {
    const { dir, frontendSrc } = createTempProject();
    fs.writeFileSync(
      path.join(frontendSrc, "error.ts"),
      `
export const code = "error.validation.fieldInvalid";
      `,
      "utf8",
    );

    const issues = runCheck(dir);
    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("lint: contract-literal-ok");
  });

  it("fails when line-level annotation has no reason", () => {
    const { dir, frontendSrc } = createTempProject();
    fs.writeFileSync(
      path.join(frontendSrc, "bad.ts"),
      `
// lint: contract-literal-ok -
export const code = "error.validation.fieldInvalid";
      `,
      "utf8",
    );

    const issues = runCheck(dir);
    expect(issues).toHaveLength(1);
  });

  it("ignores diagnostic messages that only mention step tokens", () => {
    const { dir, frontendSrc } = createTempProject();
    fs.writeFileSync(
      path.join(frontendSrc, "diagnostic.ts"),
      `
export const message = "step.set.var requires non-empty 'name'";
      `,
      "utf8",
    );

    const issues = runCheck(dir);
    expect(issues).toHaveLength(0);
  });

  it("ignores i18n translation keys", () => {
    const { dir, frontendSrc } = createTempProject();
    fs.writeFileSync(
      path.join(frontendSrc, "i18n.ts"),
      `
const t = (key: string) => key;
void t("error.auth.loginResponseInvalid");
      `,
      "utf8",
    );

    const issues = runCheck(dir);
    expect(issues).toHaveLength(0);
  });

  it("ignores generated and test files", () => {
    const { dir, frontendSrc } = createTempProject();
    fs.writeFileSync(path.join(frontendSrc, "types.gen.ts"), `export const x = "workflow.invalid";`, "utf8");
    fs.writeFileSync(path.join(frontendSrc, "foo.test.ts"), `export const x = "workflow.invalid";`, "utf8");

    const issues = runCheck(dir);
    expect(issues).toHaveLength(0);
  });
});
