import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { runCheck } from "./never_casts";

const temporaryDirectories: string[] = [];

const createProject = (fileName: string, contents: string): string => {
  const rootDir = fs.mkdtempSync(path.join(os.tmpdir(), "never-casts-"));
  temporaryDirectories.push(rootDir);
  const filePath = path.join(rootDir, fileName);
  fs.mkdirSync(path.dirname(filePath), { recursive: true });
  fs.writeFileSync(filePath, contents);
  return rootDir;
};

afterEach(() => {
  for (const directory of temporaryDirectories.splice(0)) fs.rmSync(directory, { recursive: true, force: true });
});

describe("never cast check", () => {
  it("finds never assertions in both TypeScript assertion forms", () => {
    const rootDir = createProject(
      "frontend/src/example.ts",
      "const first = value as never; const second = <never>value; void first; void second;",
    );
    const scriptsRoot = path.join(rootDir, "scripts");
    fs.mkdirSync(scriptsRoot, { recursive: true });
    fs.writeFileSync(path.join(scriptsRoot, "example.ts"), "const value = input as never;");

    expect(runCheck(rootDir)).toHaveLength(3);
  });

  it("does not match text that merely contains the syntax", () => {
    const rootDir = createProject("frontend/src/example.ts", 'const text = "value as never";');

    expect(runCheck(rootDir)).toEqual([]);
  });
});
