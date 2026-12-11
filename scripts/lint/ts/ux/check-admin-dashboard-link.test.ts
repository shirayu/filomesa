import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-admin-dashboard-link";

const tempDirs: string[] = [];

const createTempProject = () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "admin-dashboard-link-"));
  const adminPagesDir = path.join(dir, "frontend", "src", "pages", "admin");
  fs.mkdirSync(adminPagesDir, { recursive: true });
  tempDirs.push(dir);
  return { dir, adminPagesDir };
};

describe("check-admin-dashboard-link", () => {
  afterEach(() => {
    for (const dir of tempDirs) {
      fs.rmSync(dir, { recursive: true, force: true });
    }
    tempDirs.length = 0;
  });

  it("fails when an admin content page omits the dashboard back link contract", async () => {
    const { dir, adminPagesDir } = createTempProject();
    fs.writeFileSync(
      path.join(adminPagesDir, "users.tsx"),
      `
export function UsersPage() {
  return <PageContainer>Users</PageContainer>;
}
      `,
      "utf8",
    );

    const issues = await runCheck(dir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.file).toBe("frontend/src/pages/admin/users.tsx");
  });

  it("passes when an admin content page passes the approved backLink contract", async () => {
    const { dir, adminPagesDir } = createTempProject();
    fs.writeFileSync(
      path.join(adminPagesDir, "users.tsx"),
      `
import { getAdminDashboardBackLink, ListPageTemplate } from "@/components/layout/page-templates";

export function UsersPage() {
  return <ListPageTemplate backLink={getAdminDashboardBackLink("Admin")}>Users</ListPageTemplate>;
}
      `,
      "utf8",
    );

    await expect(runCheck(dir)).resolves.toHaveLength(0);
  });

  it("fails when an early-return page-template branch omits the dashboard back link", async () => {
    const { dir, adminPagesDir } = createTempProject();
    fs.writeFileSync(
      path.join(adminPagesDir, "users.tsx"),
      `
import { getAdminDashboardBackLink, ListPageTemplate } from "@/components/layout/page-templates";

export function UsersPage({ isLoading }: { isLoading: boolean }) {
  if (isLoading) {
    return <ListPageTemplate>Loading</ListPageTemplate>;
  }

  return <ListPageTemplate backLink={getAdminDashboardBackLink("Admin")}>Users</ListPageTemplate>;
}
      `,
      "utf8",
    );

    const issues = await runCheck(dir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.file).toBe("frontend/src/pages/admin/users.tsx");
    expect(issues[0]?.message).toContain("Every admin page template branch");
  });

  it("passes when an admin content page uses an approved admin template", async () => {
    const { dir, adminPagesDir } = createTempProject();
    fs.writeFileSync(
      path.join(adminPagesDir, "logging.tsx"),
      `
import { AdminSettingsPageTemplate } from "@/components/layout/admin-settings-page-template";

export function AdminLoggingPage() {
  return <AdminSettingsPageTemplate title="Logging" description="Logging">{() => <div />}</AdminSettingsPageTemplate>;
}
      `,
      "utf8",
    );

    await expect(runCheck(dir)).resolves.toHaveLength(0);
  });

  it("ignores the admin dashboard page itself", async () => {
    const { dir, adminPagesDir } = createTempProject();
    fs.writeFileSync(
      path.join(adminPagesDir, "root.tsx"),
      `
export function AdminDashboardPage() {
  return <PageContainer>Dashboard</PageContainer>;
}
      `,
      "utf8",
    );

    await expect(runCheck(dir)).resolves.toHaveLength(0);
  });

  it("ignores redirect-only admin pages", async () => {
    const { dir, adminPagesDir } = createTempProject();
    const mediaDir = path.join(adminPagesDir, "media");
    fs.mkdirSync(mediaDir, { recursive: true });
    fs.writeFileSync(
      path.join(mediaDir, "root.tsx"),
      `
import { Navigate } from "react-router";

export function AdminMediaRootPage() {
  return <Navigate to="/admin/media/orphans" replace />;
}
      `,
      "utf8",
    );

    await expect(runCheck(dir)).resolves.toHaveLength(0);
  });
});
