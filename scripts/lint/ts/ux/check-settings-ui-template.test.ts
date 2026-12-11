import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-settings-ui-template";

const tempDirs: string[] = [];

const createTempProject = () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "settings-ui-template-"));
  tempDirs.push(dir);
  return dir;
};

describe("check-settings-ui-template", () => {
  afterEach(() => {
    for (const dir of tempDirs) {
      fs.rmSync(dir, { recursive: true, force: true });
    }
    tempDirs.length = 0;
  });

  it("fails when settings UI uses CardTitle directly", () => {
    const dir = createTempProject();
    const filePath = path.join(dir, "frontend", "src", "features", "settings", "user", "components", "BadSettings.tsx");
    fs.mkdirSync(path.dirname(filePath), { recursive: true });
    fs.writeFileSync(filePath, "export const Bad = () => <CardTitle>Bad</CardTitle>;", "utf8");

    const issues = runCheck(dir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("PageSection");
  });

  it("fails when a settings component keeps a Card filename", () => {
    const dir = createTempProject();
    const filePath = path.join(dir, "frontend", "src", "features", "settings", "components", "LegacySettingsCard.tsx");
    fs.mkdirSync(path.dirname(filePath), { recursive: true });
    fs.writeFileSync(filePath, "export const LegacySettings = () => null;", "utf8");

    const issues = runCheck(dir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("Section or Settings naming");
  });

  it("fails when settings UI uses CardContent directly", () => {
    const dir = createTempProject();
    const filePath = path.join(dir, "frontend", "src", "features", "settings", "user", "components", "BadContent.tsx");
    fs.mkdirSync(path.dirname(filePath), { recursive: true });
    fs.writeFileSync(filePath, "export const Bad = () => <CardContent>Bad</CardContent>;", "utf8");

    const issues = runCheck(dir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("PageSection");
  });

  it("fails when settings UI reintroduces an inner Card", () => {
    const dir = createTempProject();
    const filePath = path.join(dir, "frontend", "src", "features", "settings", "user", "components", "BadSettings.tsx");
    fs.mkdirSync(path.dirname(filePath), { recursive: true });
    fs.writeFileSync(filePath, "export const Bad = () => <Card>Bad</Card>;", "utf8");

    const issues = runCheck(dir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("SettingsGroup");
  });

  it("passes when settings UI uses body components", () => {
    const dir = createTempProject();
    const filePath = path.join(
      dir,
      "frontend",
      "src",
      "features",
      "settings",
      "user",
      "components",
      "GoodSettings.tsx",
    );
    fs.mkdirSync(path.dirname(filePath), { recursive: true });
    fs.writeFileSync(filePath, 'export const Good = () => <SettingsGroup title="Good">body</SettingsGroup>;', "utf8");

    expect(runCheck(dir)).toHaveLength(0);
  });

  it("fails when a settings page places a field row directly in PageTemplateSection", () => {
    const dir = createTempProject();
    const filePath = path.join(dir, "frontend", "src", "pages", "settings", "BadPage.tsx");
    fs.mkdirSync(path.dirname(filePath), { recursive: true });
    fs.writeFileSync(
      filePath,
      'export const Bad = () => <PageTemplateSection><SettingsFormRow dirty={false} label="Bad" control="Bad" /></PageTemplateSection>;',
      "utf8",
    );

    const issues = runCheck(dir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("must be nested under SettingsGroup;");
  });

  it("passes when a settings page places field rows inside a group", () => {
    const dir = createTempProject();
    const filePath = path.join(dir, "frontend", "src", "pages", "settings", "GoodPage.tsx");
    fs.mkdirSync(path.dirname(filePath), { recursive: true });
    fs.writeFileSync(
      filePath,
      'export const Good = () => <PageTemplateSection><SettingsGroup title="Good"><SettingsFormRow dirty={false} label="Good" control="Good" /></SettingsGroup></PageTemplateSection>;',
      "utf8",
    );

    expect(runCheck(dir)).toHaveLength(0);
  });

  it("fails when settings UI reimplements SettingsGroup with a raw section", () => {
    const dir = createTempProject();
    const filePath = path.join(dir, "frontend", "src", "features", "settings", "components", "BadGroup.tsx");
    fs.mkdirSync(path.dirname(filePath), { recursive: true });
    fs.writeFileSync(
      filePath,
      'export const Bad = () => <section className="space-y-4 rounded-lg border p-4">body</section>;',
      "utf8",
    );

    const issues = runCheck(dir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("SettingsGroup");
  });

  it("passes a plain section without SettingsGroup's border/rounded classes", () => {
    const dir = createTempProject();
    const filePath = path.join(dir, "frontend", "src", "features", "settings", "components", "PlainSection.tsx");
    fs.mkdirSync(path.dirname(filePath), { recursive: true });
    fs.writeFileSync(filePath, 'export const Plain = () => <section className="space-y-4">body</section>;', "utf8");

    expect(runCheck(dir)).toHaveLength(0);
  });

  it("fails when editable settings rows omit the dirty contract", () => {
    const dir = createTempProject();
    const filePath = path.join(dir, "frontend", "src", "features", "settings", "user", "components", "BadDirty.tsx");
    fs.mkdirSync(path.dirname(filePath), { recursive: true });
    fs.writeFileSync(
      filePath,
      'export const Bad = () => <SettingsGroup title="Bad"><SettingsFormRow label="Bad" control="Bad" /></SettingsGroup>;',
      "utf8",
    );

    const issues = runCheck(dir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("dirty prop");
  });

  it("fails when settings UI imports the old Settings-owned dirty helper", () => {
    const dir = createTempProject();
    const filePath = path.join(
      dir,
      "frontend",
      "src",
      "features",
      "settings",
      "user",
      "components",
      "BadDirtyImport.tsx",
    );
    fs.mkdirSync(path.dirname(filePath), { recursive: true });
    fs.writeFileSync(
      filePath,
      'import { dirtyFieldClassName } from "./dirtyField"; export const Bad = () => null;',
      "utf8",
    );

    const issues = runCheck(dir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("components/layout/body");
  });

  it("fails when editable admin settings use an edit dialog", () => {
    const dir = createTempProject();
    const filePath = path.join(dir, "frontend", "src", "pages", "admin", "logging.tsx");
    fs.mkdirSync(path.dirname(filePath), { recursive: true });
    fs.writeFileSync(filePath, "export const Bad = () => <EditLoggingDialog />;", "utf8");

    const issues = runCheck(dir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("edit settings dialogs");
  });

  it("fails when editable admin settings use a summary card", () => {
    const dir = createTempProject();
    const filePath = path.join(dir, "frontend", "src", "pages", "admin", "model-selector.tsx");
    fs.mkdirSync(path.dirname(filePath), { recursive: true });
    fs.writeFileSync(filePath, "export const Bad = () => <ModelSelectorSettingsSummaryCard />;", "utf8");

    const issues = runCheck(dir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("summary-card edit actions");
  });

  it("fails when editable admin settings use read-only SettingField rows", () => {
    const dir = createTempProject();
    const filePath = path.join(dir, "frontend", "src", "pages", "admin", "media", "settings.tsx");
    fs.mkdirSync(path.dirname(filePath), { recursive: true });
    fs.writeFileSync(filePath, 'export const Bad = () => <SettingField label="Bad" value="Bad" />;', "utf8");

    const issues = runCheck(dir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("SettingsFormRow");
  });
});
