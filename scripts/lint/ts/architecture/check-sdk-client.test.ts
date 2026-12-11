import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-sdk-client";

const createTempProject = () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "sdk-client-check-"));
  const frontendSrc = path.join(dir, "frontend", "src");
  fs.mkdirSync(frontendSrc, { recursive: true });
  return { dir, frontendSrc };
};

describe("check-sdk-client", () => {
  const tempDirs: string[] = [];

  afterEach(() => {
    for (const dir of tempDirs) {
      fs.rmSync(dir, { recursive: true, force: true });
    }
    tempDirs.length = 0;
  });

  it("passes when sdk call includes client", () => {
    const { dir, frontendSrc } = createTempProject();
    tempDirs.push(dir);
    fs.writeFileSync(
      path.join(frontendSrc, "ok.ts"),
      `
      import { apiClient } from "@/lib/api-client";
      import { listChatSessionsApiSessionsGet } from "@/types/api/sdk.gen";
      void listChatSessionsApiSessionsGet({ client: apiClient });
      `,
      "utf8",
    );

    const issues = runCheck(dir);
    expect(issues).toHaveLength(0);
  });

  const ownerSource = `
      import { listChatSessionsApiSessionsGet } from "@/types/api/sdk.gen";
      export const apiClient = createClient();
      void listChatSessionsApiSessionsGet({ client: apiClient });
      `;

  it("passes for the canonical apiClient owner module", () => {
    const { dir, frontendSrc } = createTempProject();
    tempDirs.push(dir);
    fs.mkdirSync(path.join(frontendSrc, "lib"));
    fs.writeFileSync(path.join(frontendSrc, "lib", "api-client.ts"), ownerSource, "utf8");

    expect(runCheck(dir)).toHaveLength(0);
  });

  it("fails for another module that declares its own apiClient", () => {
    const { dir, frontendSrc } = createTempProject();
    tempDirs.push(dir);
    fs.writeFileSync(path.join(frontendSrc, "owner.ts"), ownerSource, "utf8");

    expect(runCheck(dir)).toHaveLength(1);
  });

  it("fails when sdk call omits client", () => {
    const { dir, frontendSrc } = createTempProject();
    tempDirs.push(dir);
    fs.writeFileSync(
      path.join(frontendSrc, "ng.ts"),
      `
      import { listChatSessionsApiSessionsGet } from "@/types/api/sdk.gen";
      void listChatSessionsApiSessionsGet({});
      `,
      "utf8",
    );

    const issues = runCheck(dir);
    expect(issues).toHaveLength(1);
    // regex: justified - asserts a stable source or runtime contract in a test
    expect(issues[0]?.message).toMatch(/client/);
    expect(issues[0]?.file).toContain("ng.ts");
  });

  it("fails when client is not apiClient or missing import", () => {
    const { dir, frontendSrc } = createTempProject();
    tempDirs.push(dir);
    fs.writeFileSync(
      path.join(frontendSrc, "wrong.ts"),
      `
      import { listChatSessionsApiSessionsGet } from "@/types/api/sdk.gen";
      const otherClient = {};
      void listChatSessionsApiSessionsGet({ client: otherClient });
      `,
      "utf8",
    );

    const issues = runCheck(dir);
    expect(issues).toHaveLength(1);
    // regex: justified - asserts a stable source or runtime contract in a test
    expect(issues[0]?.message).toMatch(/apiClient/);
  });

  it("fails when using shorthand client without apiClient import", () => {
    const { dir, frontendSrc } = createTempProject();
    tempDirs.push(dir);
    fs.writeFileSync(
      path.join(frontendSrc, "shorthand.ts"),
      `
      import { listChatSessionsApiSessionsGet } from "@/types/api/sdk.gen";
      const client = {};
      void listChatSessionsApiSessionsGet({ client });
      `,
      "utf8",
    );

    const issues = runCheck(dir);
    expect(issues).toHaveLength(1);
    // regex: justified - asserts a stable source or runtime contract in a test
    expect(issues[0]?.message).toMatch(/explicit "client: apiClient"/);
  });
});
