import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, describe, expect, it } from "vitest";
import { collectRepositoryFiles, STANDARD_EXCLUDED_DIRECTORIES } from "./repository-files";

const temporaryDirectories: string[] = [];

const writeFile = (root: string, relativePath: string): void => {
  const filePath = path.join(root, relativePath);
  fs.mkdirSync(path.dirname(filePath), { recursive: true });
  fs.writeFileSync(filePath, "fixture", "utf8");
};

describe("collectRepositoryFiles", () => {
  afterEach(() => {
    for (const directory of temporaryDirectories) fs.rmSync(directory, { recursive: true, force: true });
    temporaryDirectories.length = 0;
  });

  it("recursively collects files from explicit roots with standard exclusions", () => {
    const root = fs.mkdtempSync(path.join(os.tmpdir(), "repository-files-"));
    temporaryDirectories.push(root);
    writeFile(root, "src/nested/sample.ts");
    writeFile(root, "other/sample.tsx");
    for (const excluded of STANDARD_EXCLUDED_DIRECTORIES) writeFile(root, `src/${excluded}/ignored.ts`);

    expect(collectRepositoryFiles([path.join(root, "src"), path.join(root, "other")])).toEqual([
      path.join(root, "src/nested/sample.ts"),
      path.join(root, "other/sample.tsx"),
    ]);
  });

  it("supports checker-specific exclusions, extensions, and file predicates", () => {
    const root = fs.mkdtempSync(path.join(os.tmpdir(), "repository-files-"));
    temporaryDirectories.push(root);
    writeFile(root, "src/keep.ts");
    writeFile(root, "src/keep.test.ts");
    writeFile(root, "src/keep.tsx");
    writeFile(root, "test/ignored.ts");

    expect(
      collectRepositoryFiles([root], {
        additionalExcludedDirectories: ["test"],
        extensions: [".ts"],
        includeFile: (filePath) => !filePath.endsWith(".test.ts"),
      }),
    ).toEqual([path.join(root, "src/keep.ts")]);
  });

  it("returns an empty set for missing roots", () => {
    const root = fs.mkdtempSync(path.join(os.tmpdir(), "repository-files-"));
    temporaryDirectories.push(root);

    expect(collectRepositoryFiles([path.join(root, "missing")])).toEqual([]);
  });
});
