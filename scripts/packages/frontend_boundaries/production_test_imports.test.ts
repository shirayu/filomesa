import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { runCheck } from "./production_test_imports";

const temporaryDirectories: string[] = [];

const createProject = (files: Record<string, string>): string => {
  const rootDir = fs.mkdtempSync(path.join(os.tmpdir(), "production-test-imports-"));
  temporaryDirectories.push(rootDir);
  for (const [relativeFile, contents] of Object.entries(files)) {
    const filePath = path.join(rootDir, relativeFile);
    fs.mkdirSync(path.dirname(filePath), { recursive: true });
    fs.writeFileSync(filePath, contents);
  }
  return rootDir;
};

afterEach(() => {
  for (const directory of temporaryDirectories.splice(0)) fs.rmSync(directory, { recursive: true, force: true });
});

describe("production test import check", () => {
  it("finds static, type-only, dynamic, require, and re-export test imports", () => {
    const rootDir = createProject({
      "tsconfig.json": JSON.stringify({ compilerOptions: { baseUrl: ".", paths: { "@/*": ["frontend/src/*"] } } }),
      "frontend/src/test/utils/fixture.ts": "export type Fixture = string; export const fixture = 1;",
      "frontend/src/app.ts": `
        import { fixture } from "@/test/utils/fixture";
        import type { Fixture } from "@/test/utils/fixture";
        export { fixture } from "@/test/utils/fixture";
        void import("@/test/utils/fixture");
        require("@/test/utils/fixture");
        const value: Fixture = String(fixture);
        void value;
      `,
    });

    expect(runCheck(rootDir)).toHaveLength(5);
  });

  it("allows test sources and production imports that resolve to production files", () => {
    const rootDir = createProject({
      "frontend/src/shared/value.ts": "export const value = 1;",
      "frontend/src/test/utils/fixture.ts": "export const fixture = 1;",
      "frontend/src/app.ts": `import { value } from "./shared/value"; void value;`,
      "frontend/src/app.test.ts": `import { fixture } from "./test/utils/fixture"; void fixture;`,
    });

    expect(runCheck(rootDir)).toEqual([]);
  });

  it("checks generated frontend sources as production code", () => {
    const rootDir = createProject({
      "frontend/src/test/fixture.ts": "export const fixture = 1;",
      "frontend/src/types/api/zod.gen.ts": `import { fixture } from "@/test/fixture"; void fixture;`,
    });

    expect(runCheck(rootDir)).toHaveLength(1);
  });
});
