import {
  callOracle,
  type ExtractorRowOracle,
  entry,
  jsxOracle,
  jsxPrelude,
  objectOracle,
} from "./widening-extractor-oracle-builders.test-support";
import { additionalRowOracles } from "./widening-extractor-oracles-extra.test-support";

export type {
  DeclarationOrigin,
  ExpectedJsxPropSlot,
  ExpectedObjectPropertySlot,
  ExpectedParameterSlot,
  ExtractorRowOracle,
} from "./widening-extractor-oracle-builders.test-support";

const importedAliasVariable: ExtractorRowOracle = {
  sourceFiles: [
    { path: "contracts.ts", source: "export type ImportedAlias = string;" },
    {
      path: "sample.tsx",
      source:
        'import type { ImportedAlias } from "./contracts.js"; declare const selected: string; const value: ImportedAlias = selected;',
    },
  ],
  selectedExpression: "selected",
  expectedOwnerTypeNodeText: "ImportedAlias",
  expectedLeafTypeNodeText: "ImportedAlias",
  expectedOwnerDeclarationOrigin: "entry",
  expectedLeafDeclarationOrigin: "entry",
};

const importedAliasObject: ExtractorRowOracle = {
  sourceFiles: [
    {
      path: "contracts.ts",
      source: "export type ImportedAlias = string; export interface ImportedOptions { role: ImportedAlias; }",
    },
    {
      path: "sample.tsx",
      source:
        'import type { ImportedOptions } from "./contracts.js"; declare const selected: string; declare function accept(options: ImportedOptions): void; accept({ role: selected });',
    },
  ],
  selectedExpression: "selected",
  expectedArgumentIndex: 0,
  expectedParameterDeclarationText: "options: ImportedOptions",
  expectedOwnerTypeNodeText: "ImportedOptions",
  expectedLeafTypeNodeText: "ImportedAlias",
  expectedOwnerDeclarationOrigin: "entry",
  expectedLeafDeclarationOrigin: "imported",
  expectedPropertyName: "role",
  expectedObjectPropertySlot: { kind: "exact", declarationText: "role: ImportedAlias;", typeNodeText: "ImportedAlias" },
};

const importedAliasJsx: ExtractorRowOracle = {
  sourceFiles: [
    {
      path: "contracts.ts",
      source: "export type ImportedAlias = string; export interface ImportedProps { value: ImportedAlias; }",
    },
    {
      path: "sample.tsx",
      source: `${jsxPrelude} import type { ImportedProps } from "./contracts.js"; declare const selected: string; declare function Component(props: ImportedProps): any; <Component value={selected} />;`,
    },
  ],
  selectedExpression: "selected",
  expectedOwnerTypeNodeText: "ImportedAlias",
  expectedLeafTypeNodeText: "ImportedAlias",
  expectedOwnerDeclarationOrigin: "imported",
  expectedLeafDeclarationOrigin: "imported",
  expectedJsxPropName: "value",
  expectedJsxTagText: "Component",
  expectedJsxPropSlot: {
    kind: "exact",
    propDeclarationText: "value: ImportedAlias;",
    componentDeclarationText: "declare function Component(props: ImportedProps): any;",
    typeNodeText: "ImportedAlias",
  },
  expectedComponentDeclarationOrigin: "entry",
};

export const rowOracles: Readonly<Record<string, ExtractorRowOracle>> = {
  "direct-variable-initializer": {
    sourceFiles: entry("declare const selected: string; const value: string = selected;"),
    selectedExpression: "selected",
    expectedOwnerTypeNodeText: "string",
    expectedLeafTypeNodeText: "string",
    expectedOwnerDeclarationOrigin: "entry",
    expectedLeafDeclarationOrigin: "entry",
  },
  "direct-assignment-rhs": {
    sourceFiles: entry("declare const selected: string; let value: string; value = selected;"),
    selectedExpression: "selected",
    expectedOwnerTypeNodeText: "string",
    expectedLeafTypeNodeText: "string",
    expectedOwnerDeclarationOrigin: "entry",
    expectedLeafDeclarationOrigin: "entry",
  },
  "direct-return-statement": {
    sourceFiles: entry("declare const selected: string; function read(): string { return selected; }"),
    selectedExpression: "selected",
    expectedOwnerTypeNodeText: "string",
    expectedLeafTypeNodeText: "string",
    expectedOwnerDeclarationOrigin: "entry",
    expectedLeafDeclarationOrigin: "entry",
  },
  "direct-arrow-body": {
    sourceFiles: entry("declare const selected: string; const read = (): string => selected;"),
    selectedExpression: "selected",
    expectedOwnerTypeNodeText: "string",
    expectedLeafTypeNodeText: "string",
    expectedOwnerDeclarationOrigin: "entry",
    expectedLeafDeclarationOrigin: "entry",
  },
  "direct-call-argument": callOracle("string"),
  "direct-object-property": objectOracle("string"),
  "direct-jsx-prop-self-closing": jsxOracle("string"),
  "direct-jsx-prop-opening": {
    ...jsxOracle("string"),
    sourceFiles: entry(
      `${jsxPrelude} declare const selected: string; declare function Component(props: { value: string }): any; <Component value={selected}></Component>;`,
    ),
  },
  "direct-callback-return": {
    sourceFiles: entry(
      "declare const selected: string; declare function accept(read: () => string): void; accept((): string => selected);",
    ),
    selectedExpression: "selected",
    expectedOwnerTypeNodeText: "string",
    expectedLeafTypeNodeText: "string",
    expectedOwnerDeclarationOrigin: "entry",
    expectedLeafDeclarationOrigin: "entry",
  },
  "literal-union-call-argument": callOracle('"a" | "b"', '"a"'),
  "same-file-alias-call-argument": {
    ...callOracle("Alias"),
    sourceFiles: entry(
      "type Alias = string; declare const selected: Alias; declare function accept(value: Alias): void; accept(selected);",
    ),
  },
  "same-file-alias-object-property": {
    ...objectOracle("Alias"),
    sourceFiles: entry(
      "type Alias = string; declare const selected: Alias; declare function accept(options: { role: Alias }): void; accept({ role: selected });",
    ),
  },
  "imported-alias-variable": importedAliasVariable,
  "imported-alias-object-property": importedAliasObject,
  "imported-alias-jsx-props": importedAliasJsx,
  "object-shorthand-property": {
    sourceFiles: entry(
      "declare const selected: string; declare function accept(options: { selected: string }): void; accept({ selected });",
    ),
    selectedExpression: "selected",
    selectedExpressionOccurrence: 1,
    expectedArgumentIndex: 0,
    expectedParameterDeclarationText: "options: { selected: string }",
    expectedOwnerTypeNodeText: "{ selected: string }",
    expectedLeafTypeNodeText: "string",
    expectedOwnerDeclarationOrigin: "entry",
    expectedLeafDeclarationOrigin: "entry",
    expectedPropertyName: "selected",
    expectedObjectPropertySlot: { kind: "exact", declarationText: "selected: string", typeNodeText: "string" },
  },
  "resolved-overload-call": {
    sourceFiles: entry(
      "declare const selected: string; declare function accept(value: string): void; declare function accept(value: number): void; accept(selected);",
    ),
    selectedExpression: "selected",
    expectedArgumentIndex: 0,
    expectedParameterSlot: { kind: "exact", declarationText: "value: string", typeNodeText: "string" },
    expectedParameterDeclarationText: "value: string",
    expectedOwnerTypeNodeText: "string",
    expectedLeafTypeNodeText: "string",
  },
  "optional-parameter-call": {
    sourceFiles: entry(
      "declare const selected: string; declare function accept(value?: string): void; accept(selected);",
    ),
    selectedExpression: "selected",
    expectedArgumentIndex: 0,
    expectedParameterSlot: { kind: "exact", declarationText: "value?: string", typeNodeText: "string" },
    expectedParameterDeclarationText: "value?: string",
    expectedOwnerTypeNodeText: "string",
    expectedLeafTypeNodeText: "string",
    expectedOwnerDeclarationOrigin: "entry",
    expectedLeafDeclarationOrigin: "entry",
  },
  "ambiguous-overload": {
    sourceFiles: entry(
      "declare const selected: string | number; declare function accept(value: string): void; declare function accept(value: number): void; accept(selected);",
    ),
    selectedExpression: "selected",
    expectedArgumentIndex: 0,
    expectedParameterSlot: { kind: "unavailable", reason: "ambiguous_overload" },
  },
  "rest-parameter": {
    sourceFiles: entry(
      "declare const selected: string[]; declare function accept(...values: string[]): void; accept(...selected);",
    ),
    selectedExpression: "...selected",
    expectedArgumentIndex: 0,
    expectedParameterSlot: {
      kind: "unavailable",
      reason: "rest_parameter",
      declarationText: "...values: string[]",
      typeNodeText: "string[]",
    },
    expectedRestParameterDeclarationText: "...values: string[]",
    expectedOwnerTypeNodeText: "string[]",
    expectedLeafTypeNodeText: "string[]",
  },
  "nested-object-path": {
    sourceFiles: entry(
      "declare const selected: string; declare function accept(options: { filters: { role: string } }): void; accept({ filters: { role: selected } });",
    ),
    selectedExpression: "selected",
    expectedLeafTypeNodeText: "string",
    expectedPropertyName: "role",
    expectedObjectPropertySlot: { kind: "unavailable", reason: "nested_path" },
  },
  "unresolved-boundary": callOracle("MissingBoundary"),
  "generic-alias-same-file": {
    ...callOracle("Box<string>"),
    sourceFiles: entry(
      "type Box<T> = T; declare const selected: string; declare function accept(value: Box<string>): void; accept(selected);",
    ),
  },
  "generic-alias-imported": {
    sourceFiles: [
      { path: "contracts.ts", source: "export type Box<T> = T;" },
      {
        path: "sample.tsx",
        source:
          'import type { Box } from "./contracts.js"; declare const selected: string; declare function accept(value: Box<string>): void; accept(selected);',
      },
    ],
    selectedExpression: "selected",
    expectedArgumentIndex: 0,
    expectedParameterSlot: { kind: "exact", declarationText: "value: Box<string>", typeNodeText: "Box<string>" },
    expectedParameterDeclarationText: "value: Box<string>",
    expectedOwnerTypeNodeText: "Box<string>",
    expectedLeafTypeNodeText: "Box<string>",
  },
  "wrapped-generic-alias": {
    ...callOracle("Wrapper<string>"),
    sourceFiles: entry(
      "type Box<T> = T; type Wrapper<T> = Box<T>; declare const selected: string; declare function accept(value: Wrapper<string>): void; accept(selected);",
    ),
  },
  "conditional-alias": {
    ...callOracle("Conditional<string>"),
    sourceFiles: entry(
      "type Conditional<T> = T extends string ? string : never; declare const selected: string; declare function accept(value: Conditional<string>): void; accept(selected);",
    ),
  },
  "wrapped-conditional-alias": {
    ...callOracle("WrappedConditional<string>"),
    sourceFiles: entry(
      "type Conditional<T> = T extends string ? string : never; type WrappedConditional<T> = Conditional<T>; declare const selected: string; declare function accept(value: WrappedConditional<string>): void; accept(selected);",
    ),
  },
  "mapped-type": {
    ...callOracle('Mapped<"role">', "{ role: string }"),
    sourceFiles: entry(
      'type Mapped<K extends string> = { [P in K]: string }; declare const selected: { role: string }; declare function accept(value: Mapped<"role">): void; accept(selected);',
    ),
  },
  "indexed-access-type": {
    ...callOracle('Indexed["role"]'),
    sourceFiles: entry(
      'interface Indexed { role: string; } declare const selected: string; declare function accept(value: Indexed["role"]): void; accept(selected);',
    ),
  },
  "utility-type": {
    ...callOracle('Pick<Source, "role">["role"]'),
    sourceFiles: entry(
      'interface Source { role: string; } declare const selected: string; declare function accept(value: Pick<Source, "role">["role"]): void; accept(selected);',
    ),
  },
  "component-props-type": {
    ...jsxOracle('Props["value"]'),
    sourceFiles: entry(
      `${jsxPrelude} interface Props { value: string; } declare const selected: string; declare function Component(props: { value: Props["value"] }): any; <Component value={selected} />;`,
    ),
  },
  ...additionalRowOracles,
};
