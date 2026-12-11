import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-dashboard-card-template";

const tempDirs: string[] = [];

const createDashboardFile = (
  content: string,
  relativeFile = path.join("frontend", "src", "pages", "admin", "root.tsx"),
) => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "dashboard-card-template-"));
  const filePath = path.join(dir, relativeFile);
  fs.mkdirSync(path.dirname(filePath), { recursive: true });
  fs.writeFileSync(filePath, content, "utf8");
  tempDirs.push(dir);
  return dir;
};

describe("check-dashboard-card-template", () => {
  afterEach(() => {
    for (const dir of tempDirs) {
      fs.rmSync(dir, { recursive: true, force: true });
    }
    tempDirs.length = 0;
  });

  it("fails when dashboard imports raw Card", () => {
    const dir = createDashboardFile('import { Card } from "@/components/ui/card";');

    const issues = runCheck(dir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("DashboardShortcutCard");
  });

  it("fails when dashboard reimplements shortcut links directly", () => {
    const dir = createDashboardFile(`
import { Link } from "react-router";

export const Dashboard = () => {
  return <Link to="/settings" className="group rounded-lg border bg-card p-4">Settings</Link>;
};
`);

    const issues = runCheck(dir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("DashboardShortcutCard");
  });

  it("fails when settings dashboard reimplements shortcut links", () => {
    const dir = createDashboardFile(
      `
import { Link } from "react-router";

export const Settings = () => {
  return <Link to="/settings/chat" className="rounded-md border p-3">Chat</Link>;
};
`,
      path.join("frontend", "src", "pages", "settings", "root.tsx"),
    );

    const issues = runCheck(dir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.file).toBe("frontend/src/pages/settings/root.tsx");
    expect(issues[0]?.message).toContain("DashboardShortcutCard");
  });

  it("fails when shortcut link layout classes are composed by a helper", () => {
    const dir = createDashboardFile(`
import { Link } from "react-router";
import { cn } from "@/lib/utils";

export const Dashboard = () => {
  return <Link to="/settings" className={cn("flex", "hover:bg-muted", false && "text-sm")}>Settings</Link>;
};
`);

    const issues = runCheck(dir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("DashboardShortcutCard");
  });

  it("does not treat non-router Link components as dashboard shortcuts", () => {
    const dir = createDashboardFile(`
const Link = ({ children }: { children: React.ReactNode }) => <a className="rounded-md border p-3">{children}</a>;

export const Dashboard = () => {
  return <Link>External docs</Link>;
};
`);

    expect(runCheck(dir)).toHaveLength(0);
  });

  it("passes when dashboard uses approved body components", () => {
    const dir = createDashboardFile('import { DashboardShortcutCard } from "@/components/layout/body";');

    expect(runCheck(dir)).toHaveLength(0);
  });

  it("fails when DashboardShortcutGrid wraps a single child that reimplements grid layout", () => {
    const dir = createDashboardFile(`
import { DashboardShortcutCard, DashboardShortcutGrid } from "@/components/layout/body";

export const Dashboard = () => {
  return (
    <DashboardShortcutGrid variant="standard">
      <div className="space-y-4">
        <div className="grid gap-2 sm:grid-cols-2">
          <DashboardShortcutCard to="/a" title="A" />
        </div>
      </div>
    </DashboardShortcutGrid>
  );
};
`);

    const issues = runCheck(dir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("DashboardShortcutGroupList");
  });

  it("passes when DashboardShortcutGrid renders DashboardShortcutCard directly", () => {
    const dir = createDashboardFile(`
import { DashboardShortcutCard, DashboardShortcutGrid } from "@/components/layout/body";

export const Dashboard = () => {
  return (
    <DashboardShortcutGrid variant="standard">
      <DashboardShortcutCard to="/a" title="A" />
      <DashboardShortcutCard to="/b" title="B" />
    </DashboardShortcutGrid>
  );
};
`);

    expect(runCheck(dir)).toHaveLength(0);
  });

  it("passes when DashboardShortcutGroupList is used for grouped shortcuts", () => {
    const dir = createDashboardFile(`
import { DashboardShortcutCard, DashboardShortcutGroupList } from "@/components/layout/body";

export const Dashboard = () => {
  return (
    <DashboardShortcutGroupList
      title="Shortcuts"
      groups={[{ groupId: "a", title: "A", children: <DashboardShortcutCard to="/a" title="A" /> }]}
    />
  );
};
`);

    expect(runCheck(dir)).toHaveLength(0);
  });
});
