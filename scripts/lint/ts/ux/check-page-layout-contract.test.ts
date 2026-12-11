import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-page-layout-contract";

const tempDirs: string[] = [];

const createPage = (relativeFile: string, content: string) => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "page-layout-contract-"));
  const filePath = path.join(dir, relativeFile);
  fs.mkdirSync(path.dirname(filePath), { recursive: true });
  fs.writeFileSync(filePath, content, "utf8");
  tempDirs.push(dir);
  return dir;
};

describe("check-page-layout-contract", () => {
  afterEach(() => {
    for (const dir of tempDirs) {
      fs.rmSync(dir, { recursive: true, force: true });
    }
    tempDirs.length = 0;
  });

  it("reports page-level container classes in admin pages", () => {
    const dir = createPage(
      "frontend/src/pages/admin/users.tsx",
      'export const Users = () => <div className="container mx-auto max-w-6xl p-6">Users</div>;',
    );

    const issues = runCheck(dir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("container");
  });

  it("allows layout spacing on shared body primitives", () => {
    const dir = createPage(
      "frontend/src/pages/settings/chat/root.tsx",
      'export const Chat = () => <PageSection contentClassName="space-y-6">Chat</PageSection>;',
    );

    expect(runCheck(dir)).toHaveLength(0);
  });

  it("allows small control spacing in page-owned content", () => {
    const dir = createPage(
      "frontend/src/pages/admin/users.tsx",
      'export const Users = () => <div className="flex justify-end space-x-2">Actions</div>;',
    );

    expect(runCheck(dir)).toHaveLength(0);
  });

  it("reports large stack spacing in page-owned content", () => {
    const dir = createPage(
      "frontend/src/pages/admin/users.tsx",
      'export const Users = () => <div className="space-y-6">Body</div>;',
    );

    const issues = runCheck(dir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("space-y-6");
  });

  it("reports forbidden classes passed through class name helper calls", () => {
    const dir = createPage(
      "frontend/src/pages/settings/chat/root.tsx",
      `
import { cn } from "@/lib/utils";

export const Chat = () => <section className={cn("flex", "max-w-[960px]", false && "p-2")}>Chat</section>;
`,
    );

    const issues = runCheck(dir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("max-w-[960px]");
  });

  it("checks both branches of conditional class expressions", () => {
    const dir = createPage(
      "frontend/src/pages/admin/users.tsx",
      `
export const Users = ({ compact }: { compact: boolean }) => {
  return <div className={compact ? "space-y-2" : "shadow-lg"}>Users</div>;
};
`,
    );

    const issues = runCheck(dir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("shadow-lg");
  });

  it("allows documented same-line exemptions without hiding later violations", () => {
    const dir = createPage(
      "frontend/src/pages/admin/users.tsx",
      `
export const Users = () => (
  <>
    <div className="container">Legacy shell</div> {/* lint: page-layout-exempt - removed after shell migration */}
    <div className="p-6">Body</div>
  </>
);
`,
    );

    const issues = runCheck(dir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("p-6");
  });
});
