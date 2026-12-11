import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-navigation-leave-guard";

describe("check-navigation-leave-guard", () => {
  let rootDir: string;
  let srcDir: string;

  beforeEach(() => {
    rootDir = fs.mkdtempSync(path.join(os.tmpdir(), "navigation-leave-guard-"));
    srcDir = path.join(rootDir, "frontend", "src");
    fs.mkdirSync(srcDir, { recursive: true });
  });

  afterEach(() => {
    fs.rmSync(rootDir, { recursive: true, force: true });
  });

  const writeSrc = (name: string, content: string) => {
    const filePath = path.join(srcDir, name);
    fs.mkdirSync(path.dirname(filePath), { recursive: true });
    fs.writeFileSync(filePath, content, "utf8");
  };

  it("fails on bespoke beforeunload navigation confirmation", () => {
    writeSrc(
      "features/settings/useDirtyClose.ts",
      `
export const install = () => {
  window.addEventListener("beforeunload", (event) => {
    event.preventDefault();
    event.returnValue = "";
  });
};
      `,
    );

    const issues = runCheck(rootDir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("useNavigationLeaveGuard");
  });

  it("fails on bespoke browser history leave handling", () => {
    writeSrc(
      "features/settings/useBackGuard.ts",
      `
window.history.pushState({ dirty: true }, "", window.location.href);
window.addEventListener("popstate", () => window.history.back());
      `,
    );

    const issues = runCheck(rootDir);

    expect(issues).toHaveLength(3);
  });

  it("fails on document-level link capture outside the shared guard", () => {
    writeSrc(
      "features/settings/useLinkGuard.ts",
      `
document.addEventListener("click", (event) => {
  event.preventDefault();
}, true);
      `,
    );

    const issues = runCheck(rootDir);

    expect(issues).toHaveLength(1);
  });

  it("allows the shared navigation leave guard implementation", () => {
    writeSrc(
      "hooks/useNavigationLeaveGuard.ts",
      `
window.history.pushState({ guard: true }, "", window.location.href);
window.addEventListener("popstate", () => window.history.back());
document.addEventListener("click", () => undefined, true);
      `,
    );

    expect(runCheck(rootDir)).toHaveLength(0);
  });

  it("allows reasoned exemptions for non-confirmation unload cleanup", () => {
    writeSrc(
      "features/chat/useMediaCleanup.ts",
      `
export const install = () => {
  // lint: navigation-leave-guard-exempt - flushes pending media references without blocking navigation
  window.addEventListener("beforeunload", () => flushPendingMedia());
};
      `,
    );

    expect(runCheck(rootDir)).toHaveLength(0);
  });
});
