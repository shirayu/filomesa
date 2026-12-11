import fs from "node:fs";
import ts from "@typescript/typescript6";
import { afterEach, describe, expect, it, vi } from "vitest";
import {
  cleanupWideningFixtureTempDirs,
  wideningFixtureProgramForGroups,
  wideningFixtureProgramFromFiles,
} from "./widening-harness";

afterEach(() => {
  vi.restoreAllMocks();
  cleanupWideningFixtureTempDirs();
});

describe("wideningFixtureProgramForGroups", () => {
  it("creates exactly one temp root regardless of group count, unlike one call per group", () => {
    // ts.createProgram itself cannot be spied on (frozen CJS module export), so this
    // uses mkdtempSync calls as the proxy for "how many times a full compiler host
    // was constructed": wideningFixtureProgramForGroups makes one root for all
    // groups, while calling wideningFixtureProgramFromFiles per group makes one
    // root (and one ts.createProgram call) each. groupCount is kept small since
    // each group still triggers a real ts.createProgram call, which is expensive
    // under coverage instrumentation.
    const mkdtempSpy = vi.spyOn(fs, "mkdtempSync");
    const groupCount = 3;
    const groups = Array.from({ length: groupCount }, (_, index) => ({
      groupId: `row-${index}`,
      files: [{ path: "sample.tsx", source: `type Alias = string; declare const value${index}: Alias;` }],
      entryFilePath: "sample.tsx",
    }));

    wideningFixtureProgramForGroups(groups);
    expect(mkdtempSpy).toHaveBeenCalledTimes(1);

    mkdtempSpy.mockClear();
    for (const group of groups) {
      wideningFixtureProgramFromFiles(group.files, group.entryFilePath);
    }
    expect(mkdtempSpy).toHaveBeenCalledTimes(groupCount);
  }, 20_000);

  it("isolates identically named local types per group instead of colliding", () => {
    const groups = [
      {
        groupId: "row-a",
        files: [{ path: "sample.tsx", source: 'type Alias = "a"; declare const selected: Alias;' }],
        entryFilePath: "sample.tsx",
      },
      {
        groupId: "row-b",
        files: [{ path: "sample.tsx", source: 'type Alias = "b"; declare const selected: Alias;' }],
        entryFilePath: "sample.tsx",
      },
    ];

    const programs = wideningFixtureProgramForGroups(groups);
    const rowA = programs.get("row-a");
    const rowB = programs.get("row-b");
    if (!rowA || !rowB) throw new Error("missing shared program for a group");

    const aliasTypeText = (sourceFile: ts.SourceFile, checker: ts.TypeChecker): string => {
      const declaration = sourceFile.statements.find((statement): statement is ts.TypeAliasDeclaration =>
        ts.isTypeAliasDeclaration(statement),
      );
      if (!declaration) throw new Error("missing Alias declaration");
      return checker.typeToString(checker.getTypeAtLocation(declaration));
    };

    expect(aliasTypeText(rowA.sourceFile, rowA.checker)).toBe('"a"');
    expect(aliasTypeText(rowB.sourceFile, rowB.checker)).toBe('"b"');
  });

  it("returns every fixture SourceFile through a normalized relative-path map", () => {
    const [group] = wideningFixtureProgramForGroups([
      {
        groupId: "path-map",
        files: [
          { path: "./sample.tsx", source: "const selected = 1;" },
          { path: "types\\api\\contracts.gen.ts", source: 'export type Contract = "contract";' },
        ],
        entryFilePath: "./sample.tsx",
      },
    ]).values();
    if (!group) throw new Error("missing path-map fixture group");
    expect([...group.sourceFilesByPath.keys()]).toEqual(["sample.tsx", "types/api/contracts.gen.ts"]);
    expect(group.sourceFile).toBe(group.sourceFilesByPath.get("sample.tsx"));
    expect(group.sourceFiles).toEqual([
      group.sourceFilesByPath.get("sample.tsx"),
      group.sourceFilesByPath.get("types/api/contracts.gen.ts"),
    ]);
  });

  it.each([
    [
      "duplicate group IDs",
      [
        { groupId: "same", files: [{ path: "sample.tsx", source: "" }], entryFilePath: "sample.tsx" },
        { groupId: "same", files: [{ path: "other.tsx", source: "" }], entryFilePath: "other.tsx" },
      ],
    ],
    [
      "path traversal group IDs",
      [{ groupId: "../escape", files: [{ path: "sample.tsx", source: "" }], entryFilePath: "sample.tsx" }],
    ],
    [
      "path traversal fixture paths",
      [{ groupId: "safe", files: [{ path: "../escape.tsx", source: "" }], entryFilePath: "../escape.tsx" }],
    ],
    [
      "duplicate normalized fixture paths",
      [
        {
          groupId: "safe",
          files: [
            { path: "./sample.tsx", source: "" },
            { path: "sample.tsx", source: "" },
          ],
          entryFilePath: "sample.tsx",
        },
      ],
    ],
    [
      "missing entry files",
      [{ groupId: "safe", files: [{ path: "other.tsx", source: "" }], entryFilePath: "sample.tsx" }],
    ],
  ])("rejects %s", (_name, groups) => {
    expect(() => wideningFixtureProgramForGroups(groups)).toThrow();
  });
});
