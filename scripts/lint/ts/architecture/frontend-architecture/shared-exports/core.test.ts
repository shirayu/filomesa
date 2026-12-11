import fs from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { buildExportsForFile, getSharedExportedNames } from "./core.js";
import type { ExportIndex } from "./types.js";

let tempDir: string;
let srcRoot: string;

async function writeFile(relPath: string, content: string): Promise<string> {
  const full = path.join(srcRoot, relPath);
  await fs.mkdir(path.dirname(full), { recursive: true });
  await fs.writeFile(full, content);
  return full;
}

describe("resolveFilePath / buildExportsForFile", () => {
  beforeEach(async () => {
    tempDir = await fs.mkdtemp(path.join(os.tmpdir(), "shared-exports-"));
    srcRoot = path.join(tempDir, "src");
    await fs.mkdir(srcRoot, { recursive: true });
  });

  afterEach(async () => {
    await fs.rm(tempDir, { recursive: true, force: true });
  });

  it("resolves a .ts file with explicit extension", async () => {
    const file = await writeFile("features/chat/shared/utils.ts", "export function foo() {}");
    const index: ExportIndex = new Map();
    const exports = await buildExportsForFile(file, srcRoot, index, new Set());
    expect(exports.get("foo")).toBe("function");
  });

  it("resolves a .tsx file with explicit extension", async () => {
    const file = await writeFile("features/chat/shared/Comp.tsx", "export function Bar() { return null; }");
    const index: ExportIndex = new Map();
    const exports = await buildExportsForFile(file, srcRoot, index, new Set());
    expect(exports.get("Bar")).toBe("function");
  });

  it("resolves index.ts via getSharedExportedNames when import path has no extension", async () => {
    await writeFile("features/chat/shared/index.ts", `export const greeting = "hello";`);
    const index: ExportIndex = new Map();
    const currentFile = path.join(srcRoot, "features/chat/alpha/Comp.tsx");
    // import "@/features/chat/shared" resolves to index.ts
    const names = await getSharedExportedNames("@/features/chat/shared", currentFile, srcRoot, index);
    expect(names).toContain("greeting");
  });

  it("resolves index.tsx via getSharedExportedNames when import path has no extension", async () => {
    await writeFile("features/chat/shared/index.tsx", "export const Root = () => null;");
    const index: ExportIndex = new Map();
    const currentFile = path.join(srcRoot, "features/chat/alpha/Comp.tsx");
    const names = await getSharedExportedNames("@/features/chat/shared", currentFile, srcRoot, index);
    expect(names).toContain("Root");
  });

  it("returns empty map for missing file", async () => {
    const index: ExportIndex = new Map();
    const missing = path.join(srcRoot, "nonexistent.ts");
    const exports = await buildExportsForFile(missing, srcRoot, index, new Set()).catch(() => new Map());
    expect(exports.size).toBe(0);
  });

  it("uses export index cache on second call", async () => {
    const file = await writeFile("features/chat/shared/cached.ts", "export const x = 1;");
    const index: ExportIndex = new Map();
    await buildExportsForFile(file, srcRoot, index, new Set());
    expect(index.has(file)).toBe(true);
    // Second call uses cache
    const cached = await buildExportsForFile(file, srcRoot, index, new Set());
    expect(cached.get("x")).toBe("const");
  });

  it("stops circular re-export without infinite recursion", async () => {
    await writeFile("features/chat/shared/a.ts", `export { b } from "./b.js";`);
    await writeFile("features/chat/shared/b.ts", `export { a } from "./a.js";`);
    const index: ExportIndex = new Map();
    const fileA = path.join(srcRoot, "features/chat/shared/a.ts");
    const exports = await buildExportsForFile(fileA, srcRoot, index, new Set());
    expect(exports).toBeInstanceOf(Map);
  });
});

describe("export kind detection", () => {
  beforeEach(async () => {
    tempDir = await fs.mkdtemp(path.join(os.tmpdir(), "shared-exports-"));
    srcRoot = path.join(tempDir, "src");
    await fs.mkdir(srcRoot, { recursive: true });
  });

  afterEach(async () => {
    await fs.rm(tempDir, { recursive: true, force: true });
  });

  it("detects named function export", async () => {
    const file = await writeFile("features/a/shared/x.ts", "export function fn() {}");
    const index: ExportIndex = new Map();
    const exports = await buildExportsForFile(file, srcRoot, index, new Set());
    expect(exports.get("fn")).toBe("function");
  });

  it("detects class export", async () => {
    const file = await writeFile("features/a/shared/x.ts", "export class MyClass {}");
    const index: ExportIndex = new Map();
    const exports = await buildExportsForFile(file, srcRoot, index, new Set());
    expect(exports.get("MyClass")).toBe("class");
  });

  it("detects type alias export", async () => {
    const file = await writeFile("features/a/shared/x.ts", "export type MyType = string;");
    const index: ExportIndex = new Map();
    const exports = await buildExportsForFile(file, srcRoot, index, new Set());
    expect(exports.get("MyType")).toBe("type");
  });

  it("detects interface export", async () => {
    const file = await writeFile("features/a/shared/x.ts", "export interface IFoo { x: number; }");
    const index: ExportIndex = new Map();
    const exports = await buildExportsForFile(file, srcRoot, index, new Set());
    expect(exports.get("IFoo")).toBe("interface");
  });

  it("detects enum export", async () => {
    const file = await writeFile("features/a/shared/x.ts", "export enum Color { Red, Blue }");
    const index: ExportIndex = new Map();
    const exports = await buildExportsForFile(file, srcRoot, index, new Set());
    expect(exports.get("Color")).toBe("enum");
  });

  it("detects const variable export", async () => {
    const file = await writeFile("features/a/shared/x.ts", "export const VALUE = 42;");
    const index: ExportIndex = new Map();
    const exports = await buildExportsForFile(file, srcRoot, index, new Set());
    expect(exports.get("VALUE")).toBe("const");
  });

  it("detects default export", async () => {
    const file = await writeFile("features/a/shared/x.ts", "export default function myFn() {}");
    const index: ExportIndex = new Map();
    const exports = await buildExportsForFile(file, srcRoot, index, new Set());
    expect(exports.has("default")).toBe(true);
  });

  it("detects re-export specifier", async () => {
    await writeFile("features/a/shared/base.ts", "export const base = 1;");
    const file = await writeFile("features/a/shared/x.ts", `export { base } from "./base";`);
    const index: ExportIndex = new Map();
    const exports = await buildExportsForFile(file, srcRoot, index, new Set());
    expect(exports.has("base")).toBe(true);
  });

  it("detects export * from re-export all", async () => {
    await writeFile("features/a/shared/base.ts", "export const reexported = 1;");
    const file = await writeFile("features/a/shared/x.ts", `export * from "./base";`);
    const index: ExportIndex = new Map();
    const exports = await buildExportsForFile(file, srcRoot, index, new Set());
    expect(exports.has("reexported")).toBe(true);
  });

  it("type-only re-export specifier kind is preserved from target", async () => {
    await writeFile("features/a/shared/base.ts", "export type BaseType = number;");
    const file = await writeFile("features/a/shared/x.ts", `export { type BaseType } from "./base";`);
    const index: ExportIndex = new Map();
    const exports = await buildExportsForFile(file, srcRoot, index, new Set());
    // exportKind === "type" causes the specifier to be stored as "type"
    expect(exports.get("BaseType")).toBe("type");
  });

  it("preserves aliased re-export names and resolved target kinds", async () => {
    await writeFile("features/a/shared/base.ts", "export class Foo {}");
    const file = await writeFile("features/a/shared/x.ts", `export { Foo as Bar } from "./base";`);
    const index: ExportIndex = new Map();
    const exports = await buildExportsForFile(file, srcRoot, index, new Set());
    expect(exports.get("Bar")).toBe("class");
    expect(exports.has("Foo")).toBe(false);
  });

  it("falls back to reexport kind when the target export cannot be resolved", async () => {
    await writeFile("features/a/shared/base.ts", "export const Other = 1;");
    const file = await writeFile("features/a/shared/x.ts", `export { Missing } from "./base";`);
    const index: ExportIndex = new Map();
    const exports = await buildExportsForFile(file, srcRoot, index, new Set());
    expect(exports.get("Missing")).toBe("reexport");
  });

  it("detects namespace re-export specifiers", async () => {
    await writeFile("features/a/shared/base.ts", "export const value = 1;");
    const file = await writeFile("features/a/shared/x.ts", `export * as Shared from "./base";`);
    const index: ExportIndex = new Map();
    const exports = await buildExportsForFile(file, srcRoot, index, new Set());
    expect(exports.get("Shared")).toBe("namespace");
  });

  it("distinguishes default class declarations from default identifier exports", async () => {
    const classFile = await writeFile("features/a/shared/default-class.ts", "export default class Foo {}");
    const identifierFile = await writeFile(
      "features/a/shared/default-identifier.ts",
      "const Foo = 1;\nexport default Foo;",
    );
    const index: ExportIndex = new Map();

    expect((await buildExportsForFile(classFile, srcRoot, index, new Set())).get("default")).toBe("class");
    expect((await buildExportsForFile(identifierFile, srcRoot, index, new Set())).get("default")).toBe("unknown");
  });
});

describe("getSharedExportedNames", () => {
  beforeEach(async () => {
    tempDir = await fs.mkdtemp(path.join(os.tmpdir(), "shared-exports-"));
    srcRoot = path.join(tempDir, "src");
    await fs.mkdir(srcRoot, { recursive: true });
  });

  afterEach(async () => {
    await fs.rm(tempDir, { recursive: true, force: true });
  });

  it("returns null for external import", async () => {
    const currentFile = path.join(srcRoot, "features/chat/alpha/Comp.tsx");
    const index: ExportIndex = new Map();
    const result = await getSharedExportedNames("react", currentFile, srcRoot, index);
    expect(result).toBeNull();
  });

  it("returns null when resolved file is not a shared module", async () => {
    await writeFile("features/chat/utils/helper.ts", "export const x = 1;");
    const currentFile = path.join(srcRoot, "features/chat/alpha/Comp.tsx");
    const index: ExportIndex = new Map();
    const result = await getSharedExportedNames("@/features/chat/utils/helper", currentFile, srcRoot, index);
    expect(result).toBeNull();
  });

  it("returns null when an import path with an explicit extension does not exist", async () => {
    const currentFile = path.join(srcRoot, "features/chat/alpha/Comp.tsx");
    const index: ExportIndex = new Map();
    const result = await getSharedExportedNames("@/features/chat/shared/missing.ts", currentFile, srcRoot, index);
    expect(result).toBeNull();
  });

  it("returns export names for shared module via alias import", async () => {
    await writeFile("features/chat/shared/utils.ts", "export const sharedFn = () => {};");
    const currentFile = path.join(srcRoot, "features/chat/alpha/Comp.tsx");
    const index: ExportIndex = new Map();
    const result = await getSharedExportedNames("@/features/chat/shared/utils", currentFile, srcRoot, index);
    expect(result).toContain("sharedFn");
  });

  it("returns export names for shared module via relative import", async () => {
    await writeFile("features/chat/shared/utils.ts", "export const relFn = () => {};");
    const currentFile = path.join(srcRoot, "features/chat/shared/other.ts");
    const index: ExportIndex = new Map();
    const result = await getSharedExportedNames("./utils", currentFile, srcRoot, index);
    expect(result).toContain("relFn");
  });
});
