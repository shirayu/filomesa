import {
  callOracle,
  type ExtractorRowOracle,
  entry,
  jsxPrelude,
} from "./widening-extractor-oracle-builders.test-support";

export const additionalRowOracles: Readonly<Record<string, ExtractorRowOracle>> = {
  "generic-owner-object": {
    sourceFiles: entry(
      "declare const selected: string; declare function accept<T>(options: { role: T }): void; accept({ role: selected });",
    ),
    selectedExpression: "selected",
    expectedPropertyName: "role",
    expectedOwnerTypeNodeText: "{ role: T }",
    expectedLeafTypeNodeText: "T",
    expectedObjectPropertySlot: { kind: "exact", declarationText: "role: T", typeNodeText: "T" },
  },
  "conditional-owner-object": {
    sourceFiles: entry(
      "type Conditional<T> = T extends string ? string : never; declare function accept<T>(options: { role: Conditional<T> }): void; function forward<T>(input: Conditional<T>): void { accept({ role: input }); }",
    ),
    selectedExpression: "input",
    expectedPropertyName: "role",
    expectedOwnerTypeNodeText: "{ role: Conditional<T> }",
    expectedLeafTypeNodeText: "Conditional<T>",
    expectedObjectPropertySlot: {
      kind: "exact",
      declarationText: "role: Conditional<T>",
      typeNodeText: "Conditional<T>",
    },
  },
  "direct-concrete-array": callOracle("string[]", "string[]"),
  "direct-concrete-tuple": callOracle("[string]", "[string]"),
  "inference-derived-callback": {
    sourceFiles: entry(
      "declare const selected: string; declare function accept<T>(read: () => T): void; accept(() => selected);",
    ),
    selectedExpression: "selected",
    expectedOwnerDeclarationOrigin: "entry",
  },
  "recursive-alias-guard": {
    ...callOracle("Recursive<string>"),
    sourceFiles: entry(
      "type Recursive<T> = T | Recursive<T[]>; declare const selected: string; declare function accept(value: Recursive<string>): void; accept(selected);",
    ),
  },
  "direct-type-parameter": {
    sourceFiles: entry("function read<T>(selected: T): void { const value: T = selected; }"),
    selectedExpression: "selected",
    expectedOwnerTypeNodeText: "T",
    expectedLeafTypeNodeText: "T",
  },
  "constraint-derived-type-parameter": {
    sourceFiles: entry("function read<T extends string>(selected: T): void { const value: T = selected; }"),
    selectedExpression: "selected",
    expectedOwnerTypeNodeText: "T",
    expectedLeafTypeNodeText: "T",
  },
  "generic-array": {
    sourceFiles: entry(
      "declare function accept<T>(values: T[]): void; function forward<T>(input: T): void { accept([input]); }",
    ),
    selectedExpression: "input",
    expectedArgumentIndex: 0,
    expectedParameterSlot: { kind: "exact", declarationText: "values: T[]", typeNodeText: "T[]" },
    expectedParameterDeclarationText: "values: T[]",
    expectedOwnerTypeNodeText: "T[]",
    expectedLeafTypeNodeText: "T[]",
  },
  "readonly-generic-array": {
    sourceFiles: entry(
      "declare function accept<T>(values: ReadonlyArray<T>): void; function forward<T>(input: T): void { accept([input]); }",
    ),
    selectedExpression: "input",
    expectedArgumentIndex: 0,
    expectedParameterSlot: {
      kind: "exact",
      declarationText: "values: ReadonlyArray<T>",
      typeNodeText: "ReadonlyArray<T>",
    },
    expectedParameterDeclarationText: "values: ReadonlyArray<T>",
    expectedOwnerTypeNodeText: "ReadonlyArray<T>",
    expectedLeafTypeNodeText: "ReadonlyArray<T>",
  },
  "generic-object-property": {
    sourceFiles: entry(
      "declare function accept<T>(options: { role: T }): void; function forward<T>(input: T): void { accept({ role: input }); }",
    ),
    selectedExpression: "input",
    expectedPropertyName: "role",
    expectedOwnerTypeNodeText: "{ role: T }",
    expectedLeafTypeNodeText: "T",
    expectedObjectPropertySlot: { kind: "exact", declarationText: "role: T", typeNodeText: "T" },
  },
  "generic-callback-return": {
    sourceFiles: entry(
      "declare function accept<T>(read: () => T): void; function forward<T>(input: T): void { accept(() => input); }",
    ),
    selectedExpression: "input",
    expectedOwnerDeclarationOrigin: "entry",
  },
  "dynamic-computed-key": {
    sourceFiles: entry(
      "declare const key: string; declare const selected: string; declare function accept(options: { role: string }): void; accept({ [key]: selected });",
    ),
    selectedExpression: "selected",
    expectedArgumentIndex: 0,
    expectedParameterDeclarationText: "options: { role: string }",
    expectedObjectPropertySlot: { kind: "absent", reason: "dynamic_key" },
  },
  "namespace-member-jsx": {
    sourceFiles: entry(
      `${jsxPrelude} declare const selected: string; declare namespace UI { function Input(props: { role: string }): any; } <UI.Input role={selected} />;`,
    ),
    selectedExpression: "selected",
    expectedJsxPropName: "role",
    expectedJsxTagText: "UI.Input",
    expectedJsxPropSlot: { kind: "absent", reason: "namespace_or_member_jsx" },
  },
  "non-rest-arity-mismatch": {
    sourceFiles: entry(
      "declare const selected: string; declare function accept(value: string): void; accept(1, selected);",
    ),
    selectedExpression: "selected",
    expectedArgumentIndex: 1,
    expectedParameterSlot: { kind: "absent", reason: "arity_mismatch" },
  },
  "interprocedural-object-flow": {
    sourceFiles: entry(
      "declare const selected: string; function build(): { role: string } { const options = { role: selected }; return options; } declare function accept(options: { role: string }): void; accept(build());",
    ),
    selectedExpression: "selected",
    expectedPropertyName: "role",
    expectedObjectPropertySlot: { kind: "absent", reason: "interprocedural_flow" },
  },
  "unresolved-target": callOracle("MissingTarget"),
  "primitive-type-exempt-non-interference": {
    sourceFiles: entry("declare const selected: string; selected;"),
    selectedExpression: "selected",
    expectedEvidence: false,
  },
  "closed-contract-boundary-exempt-tag": {
    sourceFiles: entry("declare const selected: string; selected;"),
    selectedExpression: "selected",
    expectedEvidence: false,
  },
};
