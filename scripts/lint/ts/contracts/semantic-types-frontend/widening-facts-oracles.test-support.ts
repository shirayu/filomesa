import type { ResolverInventoryRow } from "../closed-contract-widening/inventory-schema";
import type { ExtractorRowOracle } from "./widening-extractor-oracle-builders.test-support";
import { rowOracles } from "./widening-extractor-oracles.test-support";
import type { WideningFixtureFile } from "./widening-harness";

const GENERATED_CONTRACT_FILE: WideningFixtureFile = {
  path: "types/api/contracts.gen.ts",
  source: [
    'export const SOURCE_CONTRACT = { A: "a", B: "b" } as const;',
    "export type SourceContract = (typeof SOURCE_CONTRACT)[keyof typeof SOURCE_CONTRACT];",
  ].join("\n"),
};

const SOURCE_IMPORT = 'import type { SourceContract } from "./types/api/contracts.gen.js"; ';

interface SourceReplacement {
  readonly from: string;
  readonly to: string;
}

export type FactsTargetKind = "string" | "raw_literal_union" | "primitive_object_property";
export type FactsTargetPayloadSource = "candidate_target_type" | "candidate_target_element_type";

interface FactsExpectedRowConfig {
  readonly sourceReplacement: SourceReplacement;
  readonly targetKind: FactsTargetKind;
  readonly targetPayloadSource: FactsTargetPayloadSource;
}

export interface FactsExpectedRowOracle {
  readonly sourceKind: "closed_contract";
  readonly sourceName: "SourceContract";
  readonly targetKind: FactsTargetKind;
  readonly targetPayloadSource: FactsTargetPayloadSource;
}

const directString = (sourceReplacement: SourceReplacement): FactsExpectedRowConfig => ({
  sourceReplacement,
  targetKind: "string",
  targetPayloadSource: "candidate_target_type",
});

const objectProperty = (sourceReplacement: SourceReplacement): FactsExpectedRowConfig => ({
  sourceReplacement,
  targetKind: "primitive_object_property",
  targetPayloadSource: "candidate_target_type",
});

const FACTS_EXPECTED_ROWS: Readonly<Record<string, FactsExpectedRowConfig>> = {
  "direct-variable-initializer": directString({ from: "selected: string", to: "selected: SourceContract" }),
  "direct-assignment-rhs": directString({ from: "selected: string", to: "selected: SourceContract" }),
  "direct-return-statement": directString({ from: "selected: string", to: "selected: SourceContract" }),
  "direct-arrow-body": directString({ from: "selected: string", to: "selected: SourceContract" }),
  "direct-call-argument": directString({ from: "selected: string", to: "selected: SourceContract" }),
  "direct-object-property": objectProperty({ from: "selected: string", to: "selected: SourceContract" }),
  "direct-jsx-prop-self-closing": directString({ from: "selected: string", to: "selected: SourceContract" }),
  "direct-jsx-prop-opening": directString({ from: "selected: string", to: "selected: SourceContract" }),
  "direct-callback-return": directString({ from: "selected: string", to: "selected: SourceContract" }),
  "literal-union-call-argument": {
    sourceReplacement: { from: 'selected: "a"', to: "selected: SourceContract" },
    targetKind: "raw_literal_union",
    targetPayloadSource: "candidate_target_type",
  },
  "same-file-alias-call-argument": directString({ from: "selected: Alias", to: "selected: SourceContract" }),
  "same-file-alias-object-property": objectProperty({ from: "selected: Alias", to: "selected: SourceContract" }),
  "imported-alias-variable": directString({ from: "selected: string", to: "selected: SourceContract" }),
  "imported-alias-object-property": objectProperty({ from: "selected: string", to: "selected: SourceContract" }),
  "imported-alias-jsx-props": directString({ from: "selected: string", to: "selected: SourceContract" }),
  "object-shorthand-property": objectProperty({ from: "selected: string", to: "selected: SourceContract" }),
  "resolved-overload-call": directString({ from: "selected: string", to: "selected: SourceContract" }),
  "optional-parameter-call": directString({ from: "selected: string", to: "selected: SourceContract" }),
  "ambiguous-overload": {
    sourceReplacement: {
      from: "selected: string | number; declare function accept(value: string): void; declare function accept(value: number)",
      to: 'selected: SourceContract; declare function accept(value: "a"): void; declare function accept(value: "b")',
    },
    targetKind: "raw_literal_union",
    targetPayloadSource: "candidate_target_type",
  },
  "rest-parameter": {
    sourceReplacement: { from: "selected: string[]", to: "selected: SourceContract[]" },
    targetKind: "string",
    targetPayloadSource: "candidate_target_element_type",
  },
  "nested-object-path": objectProperty({ from: "selected: string", to: "selected: SourceContract" }),
};

const replaceEntrySource = (
  files: readonly WideningFixtureFile[],
  entryFilePath: string,
  replacement: SourceReplacement,
): readonly WideningFixtureFile[] => {
  let replaced = false;
  const result = files.map((file) => {
    if (file.path !== entryFilePath) return file;
    if (!file.source.includes(replacement.from)) {
      throw new Error(`facts oracle source replacement is stale for ${entryFilePath}: ${replacement.from}`);
    }
    replaced = true;
    return {
      ...file,
      source: SOURCE_IMPORT + file.source.replace(replacement.from, replacement.to),
    };
  });
  if (!replaced) throw new Error(`facts oracle entry file is missing: ${entryFilePath}`);
  return [...result, GENERATED_CONTRACT_FILE];
};

export const factsOracleForRow = (row: ResolverInventoryRow): ExtractorRowOracle => {
  const id = String(row.scenario.id);
  const oracle = rowOracles[id];
  if (!oracle) throw new Error(`missing facts row oracle for ${id}`);
  if (row.stageExpectations.facts.kind !== "facts_expected") return oracle;
  const config = FACTS_EXPECTED_ROWS[id];
  if (!config) throw new Error(`missing facts expected row config for ${id}`);
  const entryFilePath = oracle.entryFilePath ?? "sample.tsx";
  return {
    ...oracle,
    sourceFiles: replaceEntrySource(oracle.sourceFiles, entryFilePath, config.sourceReplacement),
  };
};

export const factsExpectationForRow = (row: ResolverInventoryRow): FactsExpectedRowOracle => {
  if (row.stageExpectations.facts.kind !== "facts_expected") {
    throw new Error(`facts expectation requested for no-facts row: ${String(row.scenario.id)}`);
  }
  const config = FACTS_EXPECTED_ROWS[String(row.scenario.id)];
  if (!config) throw new Error(`missing facts expected row config for ${String(row.scenario.id)}`);
  return {
    sourceKind: "closed_contract",
    sourceName: "SourceContract",
    targetKind: config.targetKind,
    targetPayloadSource: config.targetPayloadSource,
  };
};

export const FACTS_EXPECTED_ORACLE_IDS = Object.keys(FACTS_EXPECTED_ROWS).sort();
