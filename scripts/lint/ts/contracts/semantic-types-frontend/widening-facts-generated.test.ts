import path from "node:path";
import ts from "@typescript/typescript6";
import { describe, expect, it } from "vitest";
import { contractSourceRegistryForProgram } from "./widening-facts";
import {
  GENERATED_SINGLETON_SOURCE_PAIRS,
  generatedAliasSyntaxInventory,
  generatedClosedSourceOracles,
  generatedSemanticBrandOracles,
} from "./widening-facts-generated-oracles.test-support";

const repositoryGeneratedProgram = (): ts.Program => {
  const root = process.cwd();
  return ts.createProgram(
    [
      path.join(root, "frontend/src/types/api/contracts.gen.ts"),
      path.join(root, "frontend/src/types/workflow/contracts.gen.ts"),
      path.join(root, "frontend/src/types/semantic-types.gen.ts"),
    ],
    {
      module: ts.ModuleKind.NodeNext,
      moduleResolution: ts.ModuleResolutionKind.NodeNext,
      target: ts.ScriptTarget.ES2022,
    },
  );
};

describe("repository generated widening source identities", () => {
  it("classifies the complete exported alias syntax inventory", () => {
    const program = repositoryGeneratedProgram();
    const inventory = generatedAliasSyntaxInventory(program, program.getTypeChecker());
    expect(inventory.singleton).toEqual(GENERATED_SINGLETON_SOURCE_PAIRS.map(({ typeName }) => typeName).sort());
    expect(inventory.indexedRuntimeMap).toHaveLength(52);
    expect(inventory.otherClosed).toEqual(["ChatParamConstraintKey", "ErrorCode"]);
    expect(inventory.otherNonClosed).toEqual([
      "ChatParamConstraint",
      "DurableControlFrame",
      "PersistedMutationEvidenceByStep",
      "PersistedMutationExecutionEvidence",
      "ProviderContractDefaults",
      "ProviderPreset",
      "ProviderRequestConstraintContract",
      "RuntimeTerminalHandoff",
      "UserSettingContractDefaults",
    ]);
  });

  it("preserves every closed contract owner identity", () => {
    const program = repositoryGeneratedProgram();
    const checker = program.getTypeChecker();
    const registry = contractSourceRegistryForProgram(program, checker);
    const oracles = generatedClosedSourceOracles(program, checker);
    expect(
      Object.fromEntries(
        ["singleton", "indexed_runtime_map", "type_only"].map((family) => [
          family,
          oracles.filter((oracle) => oracle.family === family).length,
        ]),
      ),
    ).toEqual({ singleton: 1, indexed_runtime_map: 52, type_only: 2 });
    expect(registry.closedContracts.map(({ name }) => name).sort()).toEqual(
      oracles.map(({ typeName }) => typeName).sort(),
    );
    for (const oracle of oracles) {
      const matches = registry.closedContracts.filter((contract) => contract.name === oracle.typeName);
      expect(matches, `${oracle.typeName} registry entries`).toHaveLength(1);
      const [contract] = matches;
      expect(contract?.typeSymbol, `${oracle.typeName} type symbol`).toBe(oracle.typeSymbol);
      expect(contract?.runtimeSymbol, `${oracle.typeName} runtime symbol`).toBe(oracle.runtimeSymbol);
      if (oracle.runtimeSymbol) {
        expect(contract?.typeSymbol, `${oracle.typeName} distinct owner symbols`).not.toBe(contract?.runtimeSymbol);
      }
    }
  });

  it("preserves every semantic brand owner identity", () => {
    const program = repositoryGeneratedProgram();
    const checker = program.getTypeChecker();
    const registry = contractSourceRegistryForProgram(program, checker);
    const oracles = generatedSemanticBrandOracles(program, checker);
    expect(oracles).toHaveLength(48);
    expect(registry.semanticBrands.map(({ name }) => name).sort()).toEqual(
      oracles.map(({ typeName }) => typeName).sort(),
    );
    for (const oracle of oracles) {
      const matches = registry.semanticBrands.filter((brand) => brand.name === oracle.typeName);
      expect(matches, `${oracle.typeName} registry entries`).toHaveLength(1);
      expect(matches[0]?.typeSymbol, `${oracle.typeName} type symbol`).toBe(oracle.typeSymbol);
    }
  });
});
