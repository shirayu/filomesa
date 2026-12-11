import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-safe-search-params";

describe("check-safe-search-params", () => {
  let rootDir: string;
  let srcDir: string;

  beforeEach(() => {
    rootDir = fs.mkdtempSync(path.join(os.tmpdir(), "safe-search-params-"));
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

  it("fails on direct react-router useSearchParams import", () => {
    writeSrc(
      "features/chat/useDirectUrlSync.ts",
      `
import { useSearchParams } from "react-router";

export const useDirectUrlSync = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  return { searchParams, setSearchParams };
};
      `,
    );

    const issues = runCheck(rootDir);

    expect(issues).toHaveLength(1);
    expect(issues[0]?.message).toContain("useSafeSearchParams");
  });

  it("fails on a renamed useSearchParams import", () => {
    writeSrc(
      "features/chat/useAliasedUrlSync.ts",
      `
import { useSearchParams as useRouterSearchParams } from "react-router";

export const useAliasedUrlSync = () => useRouterSearchParams();
      `,
    );

    expect(runCheck(rootDir)).toHaveLength(1);
  });

  it("allows the shared useSafeSearchParams implementation", () => {
    writeSrc(
      "hooks/useSafeSearchParams.ts",
      `
import { useSearchParams } from "react-router";

export const useSafeSearchParams = () => useSearchParams();
      `,
    );

    expect(runCheck(rootDir)).toHaveLength(0);
  });

  it("allows consumers that use the shared hook", () => {
    writeSrc(
      "features/chat/useUrlSync.ts",
      `
import { useSafeSearchParams } from "@/hooks/useSafeSearchParams";

export const useUrlSync = () => useSafeSearchParams();
      `,
    );

    expect(runCheck(rootDir)).toHaveLength(0);
  });

  it("allows a reasoned exemption", () => {
    writeSrc(
      "features/chat/useLegacyUrlSync.ts",
      `
// lint: safe-search-params-exempt - read-only global search params, never calls the setter
import { useSearchParams } from "react-router";

export const useLegacyUrlSync = () => useSearchParams()[0];
      `,
    );

    expect(runCheck(rootDir)).toHaveLength(0);
  });
});
