import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import {
  parseManifest,
  pythonDeclarations,
  runCheck,
  typescriptDeclarations,
} from "./check-doc-implementation-symbols";

const PURPOSE = `Purpose: List every concrete implementation symbol referenced by this page so
repository checks can detect drift between the documentation and the code.
Keep this manifest in sync when referenced symbols are added, renamed, moved,
or removed. This block is machine-readable and does not define a public API.`;

const manifest = (rows: string): string => `<!-- implementation-symbols
${PURPOSE}

${rows}
-->
# Implementation
`;

describe("check-doc-implementation-symbols", () => {
  let rootDir: string;

  beforeEach(() => {
    rootDir = fs.mkdtempSync(path.join(os.tmpdir(), "doc-implementation-symbols-"));
    fs.mkdirSync(path.join(rootDir, "docs"), { recursive: true });
  });

  afterEach(() => fs.rmSync(rootDir, { recursive: true, force: true }));

  const write = (relativePath: string, content: string): void => {
    const filePath = path.join(rootDir, relativePath);
    fs.mkdirSync(path.dirname(filePath), { recursive: true });
    fs.writeFileSync(filePath, content);
  };

  it("validates TypeScript and Python declarations from an opted-in document", () => {
    write(
      "docs/map.md",
      manifest(`scripts/example.py:
  - PythonContract
scripts/example.ts:
  - TYPES
  - TypeScriptContract`),
    );
    write("scripts/example.py", "class PythonContract:\n    pass\n");
    write("scripts/example.ts", "export interface TypeScriptContract {}\nexport const TYPES = [];\n");

    expect(runCheck(rootDir)).toEqual([]);
  });

  it("discovers every opted-in document without a separate inventory", () => {
    write("docs/one.md", manifest("scripts/one.ts:\n  - One"));
    write("docs/nested/two.md", manifest("scripts/two.py:\n  - Two"));
    write("docs/ignored.md", "# No manifest\n`Missing` is prose only.\n");
    write("scripts/one.ts", "export type One = string;\n");
    write("scripts/two.py", "class Two:\n    pass\n");

    expect(runCheck(rootDir)).toEqual([]);
  });

  it("ignores manifest examples inside fenced code blocks", () => {
    write("docs/example.md", `# Usage\n\n\`\`\`html\n${manifest("scripts/missing.ts:\n  - Missing")}\`\`\`\n`);

    expect(runCheck(rootDir)).toEqual([]);
  });

  it("reports missing files and declarations at manifest lines", () => {
    write(
      "docs/map.md",
      manifest(`scripts/missing.ts:
  - Gone
scripts/present.ts:
  - MissingSymbol`),
    );
    write("scripts/present.ts", "export const Present = true;\n");

    expect(runCheck(rootDir)).toEqual([
      expect.objectContaining({ file: "docs/map.md", message: expect.stringContaining("source does not exist") }),
      expect.objectContaining({ file: "docs/map.md", message: expect.stringContaining('"MissingSymbol"') }),
    ]);
  });

  it("rejects manifests after the first heading or without the required purpose", () => {
    const afterHeading = parseManifest(`# Heading\n${manifest("scripts/a.ts:\n  - A")}`, "docs/map.md");
    const wrongPurpose = parseManifest(manifest("scripts/a.ts:\n  - A").replace("Purpose:", "Reason:"), "docs/map.md");

    expect(afterHeading.issues[0]?.message).toContain("before the first heading");
    expect(wrongPurpose.issues[0]?.message).toContain("Purpose text");
  });

  it("rejects duplicate, unsorted, and malformed rows", () => {
    const duplicate = parseManifest(manifest("scripts/a.ts:\n  - A\n  - A"), "docs/map.md");
    const unsorted = parseManifest(manifest("scripts/z.ts:\n  - Z\nscripts/a.ts:\n  - A"), "docs/map.md");
    const malformed = parseManifest(manifest("scripts/a.ts:\n - A"), "docs/map.md");

    expect(duplicate.issues[0]?.message).toContain("unique");
    expect(unsorted.issues[0]?.message).toContain("sorted");
    expect(malformed.issues[0]?.message).toContain("unexpected line");
  });

  it("collects TypeScript declarations, destructuring, and named re-exports", () => {
    const declarations = typescriptDeclarations(
      `export interface Contract {}
       export const VALUE = 1, { nested: RENAMED } = source;
       export { Original as PublicName } from "./other";
       // const CommentOnly = 1;
       const text = "class StringOnly";`,
      "source.ts",
    );

    expect(declarations).toEqual(new Set(["Contract", "VALUE", "RENAMED", "PublicName", "text"]));
  });

  it("collects Python top-level declarations without accepting comments or strings", () => {
    const declarations = pythonDeclarations(`class Contract:
    pass

VALUE: str = "ok"
from package import Original as PublicName
# class CommentOnly:
TEXT = "class StringOnly"
DOC = """
class DocstringOnly:
    pass
"""
`);

    expect(declarations).toEqual(new Set(["Contract", "VALUE", "PublicName", "TEXT", "DOC"]));
  });
});
