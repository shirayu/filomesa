import fs from "node:fs";
import path from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-page-template";
import { cleanupTempPageTemplateProjects, createTempPageTemplateProject } from "./check-page-template-test-utils";

describe("check-page-template route roots", () => {
  afterEach(() => {
    cleanupTempPageTemplateProjects();
  });

  it("fails when a managed page does not use a page template", async () => {
    const { dir, pagesDir } = createTempPageTemplateProject();
    const adminDir = path.join(pagesDir, "admin");
    fs.mkdirSync(adminDir, { recursive: true });
    fs.writeFileSync(
      path.join(adminDir, "users.tsx"),
      `
export const UsersPage = () => {
  return <div className="p-6">Users</div>;
};
      `,
      "utf8",
    );

    const issues = await runCheck(dir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.file).toBe("frontend/src/pages/admin/users.tsx");
    expect(issues[0]?.message).toContain("page template");
  });

  it("passes when a page uses an approved page template", async () => {
    const { dir, pagesDir } = createTempPageTemplateProject();
    fs.writeFileSync(
      path.join(pagesDir, "settings.tsx"),
      `
import { DashboardPageTemplate } from "@/components/layout/page-templates";

export function SettingsPage() {
  return <DashboardPageTemplate title="Settings">Settings</DashboardPageTemplate>;
}
      `,
      "utf8",
    );

    await expect(runCheck(dir)).resolves.toHaveLength(0);
  });

  it("fails when an admin page uses the narrow detail page template", async () => {
    const { dir, pagesDir } = createTempPageTemplateProject();
    const adminDir = path.join(pagesDir, "admin");
    fs.mkdirSync(adminDir, { recursive: true });
    fs.writeFileSync(
      path.join(adminDir, "tokens.tsx"),
      `
import { DetailPageTemplate } from "@/components/layout/page-templates";

export default function TokensPage() {
  return <DetailPageTemplate title="Tokens">Tokens</DetailPageTemplate>;
}
      `,
      "utf8",
    );

    const issues = await runCheck(dir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.file).toBe("frontend/src/pages/admin/tokens.tsx");
    expect(issues[0]?.message).toContain("Admin and Settings pages must not use DetailPageTemplate");
  });

  it("fails when a settings page uses the narrow detail page template", async () => {
    const { dir, pagesDir } = createTempPageTemplateProject();
    const settingsDir = path.join(pagesDir, "settings", "chat");
    fs.mkdirSync(settingsDir, { recursive: true });
    fs.writeFileSync(
      path.join(settingsDir, "root.tsx"),
      `
import { DetailPageTemplate } from "@/components/layout/page-templates";

export function SettingsChatPage() {
  return <DetailPageTemplate title="Chat">Chat</DetailPageTemplate>;
}
      `,
      "utf8",
    );

    const issues = await runCheck(dir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.file).toBe("frontend/src/pages/settings/chat/root.tsx");
    expect(issues[0]?.message).toContain("Admin and Settings pages must not use DetailPageTemplate");
  });

  it("fails when a page only references a template outside the returned root", async () => {
    const { dir, pagesDir } = createTempPageTemplateProject();
    fs.writeFileSync(
      path.join(pagesDir, "bad.tsx"),
      `
import { DashboardPageTemplate } from "@/components/layout/page-templates";

export function BadPage() {
  const unused = <DashboardPageTemplate title="Unused">unused</DashboardPageTemplate>;
  return <div className="container mx-auto p-6">bad</div>;
}
      `,
      "utf8",
    );

    const issues = await runCheck(dir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("return root");
  });

  it("ignores redirect-only admin pages", async () => {
    const { dir, pagesDir } = createTempPageTemplateProject();
    const adminMediaDir = path.join(pagesDir, "admin", "media");
    fs.mkdirSync(adminMediaDir, { recursive: true });
    fs.writeFileSync(
      path.join(adminMediaDir, "root.tsx"),
      `
import { Navigate } from "react-router";
import { ROUTES } from "@/constants/routes.gen";

export function AdminMediaRootPage() {
  return <Navigate to={ROUTES.ADMIN_MEDIA_ORPHANS} replace />;
}
      `,
      "utf8",
    );

    await expect(runCheck(dir)).resolves.toHaveLength(0);
  });

  it("still requires a page template when a page renders content alongside Navigate", async () => {
    const { dir, pagesDir } = createTempPageTemplateProject();
    const adminDir = path.join(pagesDir, "admin");
    fs.mkdirSync(adminDir, { recursive: true });
    fs.writeFileSync(
      path.join(adminDir, "conditional.tsx"),
      `
import { Navigate } from "react-router";

export const ConditionalPage = ({ shouldRedirect }: { shouldRedirect: boolean }) => {
  if (shouldRedirect) {
    return <Navigate to="/somewhere" replace />;
  }
  return <div className="p-6">Content</div>;
};
      `,
      "utf8",
    );

    const issues = await runCheck(dir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.file).toBe("frontend/src/pages/admin/conditional.tsx");
  });
});
