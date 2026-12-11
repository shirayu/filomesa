import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-compat-exports-ts";

describe("check-compat-exports-ts", () => {
  let testDir: string;
  let featureDir: string;

  beforeEach(() => {
    testDir = fs.mkdtempSync(path.join(os.tmpdir(), "compat-exports-ts-"));
    featureDir = path.join(testDir, "frontend", "src", "features", "widgets");
    fs.mkdirSync(featureDir, { recursive: true });
  });

  afterEach(() => {
    fs.rmSync(testDir, { recursive: true, force: true });
  });

  it("reports a file made up entirely of re-exports", () => {
    fs.writeFileSync(
      path.join(featureDir, "facade.ts"),
      `export { Widget } from "./Widget";\nexport { OtherWidget } from "./OtherWidget";\n`,
      "utf8",
    );

    const issues = runCheck(testDir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("no implementation of its own");
  });

  it("reports a star re-export facade", () => {
    fs.writeFileSync(path.join(featureDir, "facade.ts"), `export * from "./widget-impl";\n`, "utf8");

    expect(runCheck(testDir)).toHaveLength(1);
  });

  it("reports an alias re-export facade", () => {
    fs.writeFileSync(
      path.join(featureDir, "facade.ts"),
      `export { Widget as LegacyWidget } from "./Widget";\n`,
      "utf8",
    );

    expect(runCheck(testDir)).toHaveLength(1);
  });

  it("allows files with their own implementation alongside a re-export", () => {
    fs.writeFileSync(
      path.join(featureDir, "widget.ts"),
      `export { helper } from "./helper";\n\nexport function widget() {\n  return 1;\n}\n`,
      "utf8",
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("allows a reasoned exemption comment above the first export", () => {
    fs.writeFileSync(
      path.join(featureDir, "facade.ts"),
      `// lint: compat-export-ok - cross-feature access point\nexport { Widget } from "./Widget";\n`,
      "utf8",
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("rejects an exemption comment with no reason text", () => {
    fs.writeFileSync(
      path.join(featureDir, "facade.ts"),
      `// lint: compat-export-ok -\nexport { Widget } from "./Widget";\n`,
      "utf8",
    );

    expect(runCheck(testDir)).toHaveLength(1);
  });

  it("excludes index.ts barrel files", () => {
    fs.writeFileSync(path.join(featureDir, "index.ts"), `export { Widget } from "./Widget";\n`, "utf8");

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("excludes test files", () => {
    fs.writeFileSync(path.join(featureDir, "facade.test.ts"), `export { Widget } from "./Widget";\n`, "utf8");

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("excludes generated API types directories", () => {
    const generatedDir = path.join(testDir, "frontend", "src", "types", "api");
    fs.mkdirSync(generatedDir, { recursive: true });
    fs.writeFileSync(path.join(generatedDir, "facade.ts"), `export { Widget } from "./Widget";\n`, "utf8");

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("checks scripts/*.ts in addition to frontend/src", () => {
    const scriptsDir = path.join(testDir, "scripts");
    fs.mkdirSync(scriptsDir, { recursive: true });
    fs.writeFileSync(path.join(scriptsDir, "facade.ts"), `export { Widget } from "./Widget";\n`, "utf8");

    expect(runCheck(testDir)).toHaveLength(1);
  });
});
