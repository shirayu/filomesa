import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-frontend-static-contract-tests";

const temporaryDirectories: string[] = [];

const createProject = (source: string, fileName = "frontend/src/features/chat/example.test.ts"): string => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "frontend-static-contract-tests-"));
  const filePath = path.join(root, fileName);
  fs.mkdirSync(path.dirname(filePath), { recursive: true });
  fs.writeFileSync(filePath, source);
  temporaryDirectories.push(root);
  return root;
};

describe("check-frontend-static-contract-tests", () => {
  afterEach(() => {
    for (const directory of temporaryDirectories.splice(0)) fs.rmSync(directory, { recursive: true, force: true });
  });

  it("rejects TypeScript Program construction in frontend test sources", () => {
    const root = createProject(
      [
        'import ts from "typescript";',
        'const program = ts.createProgram(["frontend/src/sample.ts"], {});',
        "void program;",
      ].join("\n"),
    );

    expect(runCheck(root).map((issue) => issue.message)).toEqual([
      "Frontend test sources must not import TypeScript for repository-wide static contract analysis; use the owning custom contract check.",
      "Frontend test sources must not construct a repository-wide TypeScript Program; use the owning custom contract check.",
    ]);
  });

  it("rejects the TypeScript 6 compiler API package in frontend test sources", () => {
    const root = createProject('import ts from "@typescript/typescript6";\nvoid ts;');

    expect(runCheck(root).map((issue) => issue.message)).toEqual([
      "Frontend test sources must not import TypeScript for repository-wide static contract analysis; use the owning custom contract check.",
    ]);
  });

  it("allows ordinary TypeScript used by non-static tests and production source", () => {
    const root = createProject('import { describe } from "vitest";\ndescribe("test", () => {});');
    fs.mkdirSync(path.join(root, "frontend/src/features/chat"), { recursive: true });
    fs.writeFileSync(
      path.join(root, "frontend/src/features/chat/production.ts"),
      'import ts from "typescript";\nvoid ts;',
    );

    expect(runCheck(root)).toEqual([]);
  });

  it("covers spec tests but ignores declaration files and other extensions", () => {
    const root = createProject('import ts from "typescript";\nvoid ts;', "frontend/src/features/chat/example.spec.tsx");
    fs.writeFileSync(
      path.join(root, "frontend/src/features/chat/example.test.d.ts"),
      'import ts from "typescript";\nvoid ts;',
    );
    fs.writeFileSync(path.join(root, "frontend/src/features/chat/example.test.js"), 'import ts from "typescript";');

    expect(runCheck(root)).toHaveLength(1);
  });
});
