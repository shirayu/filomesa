import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-test-stable-time-fixtures";

describe("check-test-stable-time-fixtures", () => {
  let rootDir: string;
  let srcDir: string;

  beforeEach(() => {
    rootDir = fs.mkdtempSync(path.join(os.tmpdir(), "test-stable-time-fixtures-"));
    srcDir = path.join(rootDir, "frontend", "src");
    fs.mkdirSync(srcDir, { recursive: true });
  });

  afterEach(() => {
    fs.rmSync(rootDir, { recursive: true, force: true });
  });

  const write = (relativePath: string, source: string) => {
    const filePath = path.join(srcDir, relativePath);
    fs.mkdirSync(path.dirname(filePath), { recursive: true });
    fs.writeFileSync(filePath, source, "utf8");
  };

  it("reports fixed date literals assigned to time-sensitive fields", () => {
    write(
      "auth/useAuth.test.ts",
      `
const user = {
  session_expires_at: "2026-06-15T12:00:00Z",
};
`,
    );

    expect(runCheck(rootDir)).toEqual([
      expect.objectContaining({
        file: "frontend/src/auth/useAuth.test.ts",
        message: expect.stringContaining('field "session_expires_at"'),
      }),
    ]);
  });

  it("reports fixed date literals nested inside expressions", () => {
    write(
      "auth/useAuth.test.ts",
      `
const user = {
  expiresAt: new Date("2026-06-15T12:00:00Z").toISOString(),
};
`,
    );

    expect(runCheck(rootDir)).toHaveLength(1);
  });

  it("reports fixed date literals in JSX props", () => {
    write(
      "components/Timer.test.tsx",
      `
const view = <Timer validUntil="2026-06-15" />;
`,
    );

    expect(runCheck(rootDir)).toHaveLength(1);
  });

  it("reports fixed date literals assigned to scheduled fields", () => {
    write(
      "jobs/scheduler.test.ts",
      `
const job = {
  scheduled_at: "2026-06-15T12:00:00Z",
};
`,
    );

    expect(runCheck(rootDir)).toHaveLength(1);
  });

  it("allows Date.now-relative values", () => {
    write(
      "auth/useAuth.test.ts",
      `
const user = {
  session_expires_at: new Date(Date.now() + 600 * 1000).toISOString(),
};
`,
    );

    expect(runCheck(rootDir)).toHaveLength(0);
  });

  it("allows stable audit fields by name", () => {
    write(
      "sessions/history.test.ts",
      `
const session = {
  created_at: "2026-06-15T12:00:00Z",
  updatedAt: "2026-06-15T12:00:00Z",
};
`,
    );

    expect(runCheck(rootDir)).toHaveLength(0);
  });

  it("allows fixed history timestamps that do not imply freshness", () => {
    write(
      "sessions/history.test.ts",
      `
const run = {
  started_at: "2026-06-15T12:00:00Z",
  completed_at: "2026-06-15T12:00:03Z",
  exported_at: "2026-06-15T12:00:05Z",
};
`,
    );

    expect(runCheck(rootDir)).toHaveLength(0);
  });

  it("allows fixed literals when the test controls system time", () => {
    write(
      "auth/useAuth.test.ts",
      `
vi.setSystemTime(new Date("2026-06-15T00:00:00Z"));
const user = {
  session_expires_at: "2026-06-15T12:00:00Z",
};
`,
    );

    expect(runCheck(rootDir)).toHaveLength(0);
  });

  it("allows reasoned exemptions", () => {
    write(
      "auth/useAuth.test.ts",
      `
const user = {
  // lint: stable-time-exempt - verifies an already expired legacy fixture
  session_expires_at: "2026-06-15T12:00:00Z",
};
`,
    );

    expect(runCheck(rootDir)).toHaveLength(0);
  });

  it("reports malformed exemptions", () => {
    write(
      "auth/useAuth.test.ts",
      `
const user = {
  // lint: stable-time-exempt
  session_expires_at: "2026-06-15T12:00:00Z",
};
`,
    );

    expect(runCheck(rootDir).map((issue) => issue.message)).toEqual([
      expect.stringContaining('requires "lint: stable-time-exempt - <reason>"'),
      expect.stringContaining("must not use a fixed date/time literal"),
    ]);
  });

  it("does not check production files", () => {
    write(
      "auth/session.ts",
      `
export const user = {
  session_expires_at: "2026-06-15T12:00:00Z",
};
`,
    );

    expect(runCheck(rootDir)).toHaveLength(0);
  });
});
