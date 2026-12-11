import ts from "@typescript/typescript6";
import { afterAll, describe, expect, it } from "vitest";
import { expressionWideningAnalysisForExpression } from "./widening";
import {
  type ContractSourceRegistry,
  contractSourceRegistryForProgram,
  wideningFactsForExpressionAnalysis,
} from "./widening-facts";
import {
  cleanupWideningFixtureTempDirs,
  expressionByText,
  requireWideningFixtureProgramForGroup,
  type WideningFixtureProgramGroup,
  wideningFixtureProgramForGroups,
  wideningFixtureProgramFromFiles,
} from "./widening-harness";

afterAll(cleanupWideningFixtureTempDirs);

const CONTRACT_PATH = "types/api/contracts.gen.ts";
const BRAND_PATH = "types/semantic-types.gen.ts";

const groups = wideningFixtureProgramForGroups([
  {
    groupId: "source-boundary-a",
    files: [
      {
        path: CONTRACT_PATH,
        source: [
          'export const GROUP_A_CONTRACT = { A: "a" } as const;',
          "export type GroupAContract = (typeof GROUP_A_CONTRACT)[keyof typeof GROUP_A_CONTRACT];",
        ].join("\n"),
      },
      {
        path: BRAND_PATH,
        source: [
          "declare const groupABrand: unique symbol;",
          'export type GroupABrand = string & { readonly [groupABrand]: "GroupABrand" };',
        ].join("\n"),
      },
      {
        path: "sample.tsx",
        source:
          'import { GROUP_A_CONTRACT } from "./types/api/contracts.gen.js"; const value: string = GROUP_A_CONTRACT.A;',
      },
    ],
    entryFilePath: "sample.tsx",
  },
  {
    groupId: "source-boundary-b",
    files: [
      {
        path: CONTRACT_PATH,
        source: [
          'export const GROUP_B_CONTRACT = { B: "b" } as const;',
          "export type GroupBContract = (typeof GROUP_B_CONTRACT)[keyof typeof GROUP_B_CONTRACT];",
        ].join("\n"),
      },
      {
        path: BRAND_PATH,
        source: [
          "declare const groupBBrand: unique symbol;",
          'export type GroupBBrand = string & { readonly [groupBBrand]: "GroupBBrand" };',
        ].join("\n"),
      },
      {
        path: "sample.tsx",
        source:
          'import { GROUP_B_CONTRACT } from "./types/api/contracts.gen.js"; const value: string = GROUP_B_CONTRACT.B;',
      },
    ],
    entryFilePath: "sample.tsx",
  },
]);

const groupA = requireWideningFixtureProgramForGroup(groups, "source-boundary-a");
const groupB = requireWideningFixtureProgramForGroup(groups, "source-boundary-b");

const selectedSourceFiles = (group: WideningFixtureProgramGroup): readonly ts.SourceFile[] => {
  const contract = group.sourceFilesByPath.get(CONTRACT_PATH);
  const brand = group.sourceFilesByPath.get(BRAND_PATH);
  if (!contract || !brand) throw new Error("source-boundary fixture is missing a generated source file");
  return [contract, brand];
};

const exportSymbol = (sourceFile: ts.SourceFile, checker: ts.TypeChecker, name: string): ts.Symbol => {
  const moduleSymbol = checker.getSymbolAtLocation(sourceFile);
  if (!moduleSymbol) throw new Error(`module symbol is missing: ${sourceFile.fileName}`);
  const symbol = checker.getExportsOfModule(moduleSymbol).find((candidate) => candidate.getName() === name);
  if (!symbol) throw new Error(`export is missing: ${name}`);
  return symbol;
};

const assertExactGroupARegistry = (registry: ContractSourceRegistry): void => {
  const contract = groupA.sourceFilesByPath.get(CONTRACT_PATH);
  const brand = groupA.sourceFilesByPath.get(BRAND_PATH);
  if (!contract || !brand) throw new Error("source-boundary fixture is missing group A sources");
  expect(registry.closedContracts.map(({ name }) => name)).toEqual(["GroupAContract"]);
  expect(registry.semanticBrands.map(({ name }) => name)).toEqual(["GroupABrand"]);
  expect(registry.closedContracts[0]?.typeSymbol).toBe(exportSymbol(contract, groupA.checker, "GroupAContract"));
  expect(registry.closedContracts[0]?.runtimeSymbol).toBe(exportSymbol(contract, groupA.checker, "GROUP_A_CONTRACT"));
  expect(registry.semanticBrands[0]?.typeSymbol).toBe(exportSymbol(brand, groupA.checker, "GroupABrand"));
};

describe("contract source registry explicit source boundary", () => {
  it("registers exactly the independently selected source identities for each group", () => {
    const registryA = contractSourceRegistryForProgram(groupA.program, groupA.checker, selectedSourceFiles(groupA));
    const registryB = contractSourceRegistryForProgram(groupB.program, groupB.checker, selectedSourceFiles(groupB));

    assertExactGroupARegistry(registryA);
    expect(registryB.closedContracts.map(({ name }) => name)).toEqual(["GroupBContract"]);
    expect(registryB.semanticBrands.map(({ name }) => name)).toEqual(["GroupBBrand"]);
    expect(registryB.closedContracts[0]?.typeSymbol).toBe(
      exportSymbol(groupB.sourceFilesByPath.get(CONTRACT_PATH)!, groupB.checker, "GroupBContract"),
    );
    expect(registryB.semanticBrands[0]?.typeSymbol).toBe(
      exportSymbol(groupB.sourceFilesByPath.get(BRAND_PATH)!, groupB.checker, "GroupBBrand"),
    );
  });

  it("keeps facts tied to the selected group's exact type and runtime symbols", () => {
    const registry = contractSourceRegistryForProgram(groupA.program, groupA.checker, selectedSourceFiles(groupA));
    const expression = expressionByText(groupA.sourceFile, "GROUP_A_CONTRACT.A");
    const analysis = expressionWideningAnalysisForExpression(expression, {
      checker: groupA.checker,
      program: groupA.program,
    });
    const facts = wideningFactsForExpressionAnalysis(analysis, {
      checker: groupA.checker,
      program: groupA.program,
      registry,
    });

    expect(facts.kind).toBe("facts");
    if (facts.kind !== "facts") return;
    expect(facts.source.typeSymbol).toBe(
      exportSymbol(groupA.sourceFilesByPath.get(CONTRACT_PATH)!, groupA.checker, "GroupAContract"),
    );
    expect(facts.source.kind).toBe("closed_contract");
    if (facts.source.kind === "closed_contract") {
      expect(facts.source.runtimeSymbol).toBe(
        exportSymbol(groupA.sourceFilesByPath.get(CONTRACT_PATH)!, groupA.checker, "GROUP_A_CONTRACT"),
      );
    }
  });

  it("fails the independent identity check when an owned source is removed or a foreign source is added", () => {
    const groupAContract = groupA.sourceFilesByPath.get(CONTRACT_PATH);
    const groupABrand = groupA.sourceFilesByPath.get(BRAND_PATH);
    const groupBContract = groupB.sourceFilesByPath.get(CONTRACT_PATH);
    if (!groupAContract || !groupABrand || !groupBContract) throw new Error("source-boundary fixture is incomplete");

    expect(() =>
      assertExactGroupARegistry(contractSourceRegistryForProgram(groupA.program, groupA.checker, [groupAContract])),
    ).toThrow();
    expect(() =>
      assertExactGroupARegistry(
        contractSourceRegistryForProgram(groupA.program, groupA.checker, [groupAContract, groupABrand, groupBContract]),
      ),
    ).toThrow();
  });

  it("fails when a faulty path supplies every shared-Program source file", () => {
    expect(() =>
      assertExactGroupARegistry(
        contractSourceRegistryForProgram(groupA.program, groupA.checker, groupA.program.getSourceFiles()),
      ),
    ).toThrow();
  });

  it("rejects a SourceFile from another Program before registry construction", () => {
    const foreign = wideningFixtureProgramFromFiles(
      [{ path: CONTRACT_PATH, source: 'export type ForeignContract = "foreign";' }],
      CONTRACT_PATH,
    );
    expect(() => contractSourceRegistryForProgram(groupA.program, groupA.checker, [foreign.sourceFile])).toThrow(
      // regex: justified - asserts a stable source or runtime contract in a test
      /does not belong to the supplied Program/,
    );
  });

  it("rejects duplicate source identity and duplicate normalized path", () => {
    const contract = groupA.sourceFilesByPath.get(CONTRACT_PATH);
    if (!contract) throw new Error("source-boundary fixture is missing group A contract");
    expect(() => contractSourceRegistryForProgram(groupA.program, groupA.checker, [contract, contract])).toThrow(
      // regex: justified - asserts a stable source or runtime contract in a test
      /duplicate contract source file identity/,
    );

    const first = ts.createSourceFile("/virtual/types/api/contracts.gen.ts", "", ts.ScriptTarget.Latest, true);
    const second = ts.createSourceFile("\\virtual\\types\\api\\contracts.gen.ts", "", ts.ScriptTarget.Latest, true);
    Object.defineProperty(second, "fileName", { value: "\\virtual\\types\\api\\contracts.gen.ts" });
    const originalGetSourceFile = groupA.program.getSourceFile;
    Object.defineProperty(groupA.program, "getSourceFile", {
      value: (fileName: string): ts.SourceFile | undefined => {
        if (fileName === first.fileName) return first;
        if (fileName === second.fileName) return second;
        return originalGetSourceFile.call(groupA.program, fileName);
      },
    });
    try {
      expect(groupA.program.getSourceFile(first.fileName)).toBe(first);
      expect(groupA.program.getSourceFile(second.fileName)).toBe(second);
      expect(() => contractSourceRegistryForProgram(groupA.program, groupA.checker, [first, second])).toThrow(
        // regex: justified - asserts a stable source or runtime contract in a test
        /duplicate normalized contract source file path/,
      );
    } finally {
      Object.defineProperty(groupA.program, "getSourceFile", { value: originalGetSourceFile });
    }
  });
});
