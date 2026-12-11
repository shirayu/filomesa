import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-frontend-notification-preference-usage";

const temporaryDirectories: string[] = [];

const createProject = (files: Record<string, string>) => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "frontend-notification-preference-usage-"));
  for (const [relativePath, source] of Object.entries(files)) {
    const filePath = path.join(root, relativePath);
    fs.mkdirSync(path.dirname(filePath), { recursive: true });
    fs.writeFileSync(filePath, source, "utf8");
  }
  temporaryDirectories.push(root);
  return root;
};

describe("check-frontend-notification-preference-usage", () => {
  afterEach(() => {
    for (const directory of temporaryDirectories) fs.rmSync(directory, { recursive: true, force: true });
    temporaryDirectories.length = 0;
  });

  it("flags direct useUserSetting imports inside the app-global notification tree", () => {
    const root = createProject({
      "frontend/src/features/notifications/NotificationCenterItem.tsx": `
import { useUserSetting } from "@/hooks/useUserSetting";
export const NotificationCenterItem = () => {
  const { setting } = useUserSetting();
  return null;
};
`,
    });
    const issues = runCheck(root);
    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("useOptionalUserSetting");
  });

  it("flags transitive imports through a shared lib (regression: NotificationCenterItem -> useDateTime -> useUserSetting)", () => {
    const root = createProject({
      "frontend/src/features/notifications/NotificationCenterItem.tsx": `
import { useDateTime } from "@/lib/datetime";
export const NotificationCenterItem = () => {
  const { formatDisplay } = useDateTime();
  return null;
};
`,
      "frontend/src/lib/datetime.ts": `
import { useUserSetting } from "@/hooks/useUserSetting";
export function useDateTime() {
  const { setting } = useUserSetting();
  return { formatDisplay: (s: string) => s };
}
`,
      "frontend/src/hooks/useUserSetting.tsx": `
export function useUserSetting() {
  return { setting: { timezone: "UTC" } };
}
`,
    });
    const issues = runCheck(root);
    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain(
      "frontend/src/features/notifications/NotificationCenterItem.tsx -> frontend/src/lib/datetime.ts:useDateTime -> @/hooks/useUserSetting",
    );
  });

  it("allows useOptionalDateTime, which does not reach useUserSetting", () => {
    const root = createProject({
      "frontend/src/features/notifications/NotificationCenterItem.tsx": `
import { useOptionalDateTime } from "@/lib/datetime";
export const NotificationCenterItem = () => {
  const { formatDisplay } = useOptionalDateTime();
  return null;
};
`,
      "frontend/src/lib/datetime.ts": `
import { useOptionalUserSetting } from "@/hooks/useUserSetting";
export function useOptionalDateTime() {
  const { setting } = useOptionalUserSetting();
  return { formatDisplay: (s: string) => s };
}
`,
      "frontend/src/hooks/useUserSetting.tsx": `
export function useOptionalUserSetting() {
  return { setting: { timezone: "UTC" } };
}
`,
    });
    expect(runCheck(root)).toHaveLength(0);
  });

  it("allows a reasoned exemption comment", () => {
    const root = createProject({
      "frontend/src/features/notifications/NotificationCenterItem.tsx": `
// lint: notification-preference-exempt - only used behind an authenticated-only sub-tree, see PR #123
import { useUserSetting } from "@/hooks/useUserSetting";
export const NotificationCenterItem = () => {
  const { setting } = useUserSetting();
  return null;
};
`,
    });
    expect(runCheck(root)).toHaveLength(0);
  });

  it("ignores files outside the notifications feature", () => {
    const root = createProject({
      "frontend/src/pages/settings.tsx": `
import { useUserSetting } from "@/hooks/useUserSetting";
export const SettingsPage = () => {
  const { setting } = useUserSetting();
  return null;
};
`,
    });
    expect(runCheck(root)).toHaveLength(0);
  });

  it("ignores test files", () => {
    const root = createProject({
      "frontend/src/features/notifications/NotificationCenterItem.test.tsx": `
import { useUserSetting } from "@/hooks/useUserSetting";
`,
    });
    expect(runCheck(root)).toHaveLength(0);
  });
});
