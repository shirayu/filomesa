import fs from "node:fs";
import path from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-page-template";
import { cleanupTempPageTemplateProjects, createTempPageTemplateProject } from "./check-page-template-test-utils";

describe("check-page-template body children", () => {
  afterEach(() => {
    cleanupTempPageTemplateProjects();
  });

  it("fails when template children use raw layout classes", async () => {
    const { dir, pagesDir } = createTempPageTemplateProject("page-template-body-");
    fs.writeFileSync(
      path.join(pagesDir, "dashboard.tsx"),
      `
import { DashboardPageTemplate } from "@/components/layout/page-templates";

export function DashboardPage() {
  return (
    <DashboardPageTemplate title="Dashboard">
      <div className="grid gap-6">cards</div>
    </DashboardPageTemplate>
  );
}
      `,
      "utf8",
    );

    const issues = await runCheck(dir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("Raw layout class");
  });

  it("fails when template children use raw Card layout components", async () => {
    const { dir, pagesDir } = createTempPageTemplateProject("page-template-body-");
    fs.writeFileSync(
      path.join(pagesDir, "settings.tsx"),
      `
import { SettingsFormPageTemplate } from "@/components/layout/page-templates";
import { Card } from "@/components/ui/card";

export function SettingsPage() {
  return (
    <SettingsFormPageTemplate title="Settings">
      <Card>settings</Card>
    </SettingsFormPageTemplate>
  );
}
      `,
      "utf8",
    );

    const issues = await runCheck(dir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("Card must be wrapped");
  });

  it("passes when template children delegate to a feature owner component", async () => {
    const { dir, pagesDir } = createTempPageTemplateProject("page-template-body-");
    fs.writeFileSync(
      path.join(pagesDir, "dashboard.tsx"),
      `
import { DashboardPageTemplate } from "@/components/layout/page-templates";
import { DashboardContent } from "@/features/dashboard/DashboardContent";

export function DashboardPage() {
  return (
    <DashboardPageTemplate title="Dashboard">
      <DashboardContent />
    </DashboardPageTemplate>
  );
}
      `,
      "utf8",
    );

    await expect(runCheck(dir)).resolves.toHaveLength(0);
  });

  it("fails when raw Card is nested behind PageTemplateSection", async () => {
    const { dir, pagesDir } = createTempPageTemplateProject("page-template-body-");
    fs.writeFileSync(
      path.join(pagesDir, "settings.tsx"),
      `
import { DashboardPageTemplate, PageTemplateSection } from "@/components/layout/page-templates";
import { Card } from "@/components/ui/card";

export function SettingsPage() {
  return (
    <DashboardPageTemplate title="Settings">
      <PageTemplateSection>
        <Card>Settings</Card>
      </PageTemplateSection>
    </DashboardPageTemplate>
  );
}
      `,
      "utf8",
    );

    const issues = await runCheck(dir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("Card must be wrapped");
  });

  it("fails when raw Card is rendered inside a template child expression", async () => {
    const { dir, pagesDir } = createTempPageTemplateProject("page-template-body-");
    fs.writeFileSync(
      path.join(pagesDir, "history.tsx"),
      'import { ListPageTemplate, PageTemplateSection } from "@/components/layout/page-templates"; import { Card } from "@/components/ui/card"; export function HistoryPage() { const sessions = [{ id: "1" }]; return <ListPageTemplate title="History"><PageTemplateSection>{sessions.map((session) => <Card key={session.id}>Session</Card>)}</PageTemplateSection></ListPageTemplate>; }',
      "utf8",
    );
    const issues = await runCheck(dir);
    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("Card must be wrapped");
  });
});
