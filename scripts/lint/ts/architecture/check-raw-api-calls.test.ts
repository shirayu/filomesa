import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-raw-api-calls";

describe("check-raw-api-calls", () => {
  let testDir: string;
  let srcDir: string;

  const writeSrcFile = (relativePath: string, content: string) => {
    const file = path.join(srcDir, relativePath);
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, content, "utf8");
  };

  beforeEach(() => {
    testDir = fs.mkdtempSync(path.join(os.tmpdir(), "raw-api-calls-"));
    srcDir = path.join(testDir, "frontend", "src");
    fs.mkdirSync(srcDir, { recursive: true });
  });

  afterEach(() => {
    fs.rmSync(testDir, { recursive: true, force: true });
  });

  it("reports raw fetch calls to API endpoints", () => {
    writeSrcFile(
      "features/chat/badFetch.ts",
      `
export const save = () => fetch("/api/sessions", { method: "POST" });
`,
    );

    const issues = runCheck(testDir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("generated SDK");
  });

  it("reports raw sendBeacon calls to API endpoints", () => {
    writeSrcFile(
      "features/chat/badBeacon.ts",
      `
export const cleanup = () => navigator.sendBeacon("/api/media/pending/deletions", JSON.stringify({ keys: [] }));
`,
    );

    const issues = runCheck(testDir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("navigator.sendBeacon");
  });

  it("reports API endpoint variables built from generated endpoint constants", () => {
    writeSrcFile(
      "features/chat/badVariable.ts",
      `
import { MEDIA_PENDING_DELETE_ENDPOINT } from "@/types/api/contracts.gen";
import { getApiBaseUrl } from "@/lib/apiBaseUrl";

const url = \`\${getApiBaseUrl()}\${MEDIA_PENDING_DELETE_ENDPOINT}\`;

export const cleanup = () => fetch(url, { method: "POST" });
`,
    );

    expect(runCheck(testDir)).toHaveLength(1);
  });

  it("allows generated SDK calls and external fetch calls", () => {
    writeSrcFile(
      "features/chat/good.ts",
      `
import { saveChatSessionApiSessionsPost } from "@/types/api/sdk.gen";

export const save = () => saveChatSessionApiSessionsPost({ body: {} });
export const fetchDocs = () => fetch("https://example.com/feed.json");
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("allows documented keepalive cleanup exemptions", () => {
    writeSrcFile(
      "features/chat/hooks/usePendingMediaCleanup.ts",
      `
import { MEDIA_PENDING_DELETE_ENDPOINT } from "@/types/api/contracts.gen";
import { getApiBaseUrl } from "@/lib/apiBaseUrl";

const url = \`\${getApiBaseUrl()}\${MEDIA_PENDING_DELETE_ENDPOINT}\`;

export const flush = () => {
  // lint: raw-api-call-exempt - unload cleanup requires keepalive fetch with CSRF header
  void fetch(url, { method: "POST", keepalive: true });
};
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("excludes generated files and tests", () => {
    writeSrcFile("types/api/sdk.gen.ts", `export const raw = () => fetch("/api/generated");`);
    writeSrcFile("features/chat/raw.test.ts", `expect(fetch("/api/test")).toBeDefined();`);

    expect(runCheck(testDir)).toHaveLength(0);
  });
});
