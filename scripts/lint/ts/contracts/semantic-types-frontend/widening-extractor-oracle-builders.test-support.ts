import type { WideningFixtureFile } from "./widening-harness";

export type DeclarationOrigin = "entry" | "imported";

export type ExpectedParameterSlot =
  | {
      readonly kind: "exact";
      readonly declarationText: string;
      readonly typeNodeText?: string;
    }
  | {
      readonly kind: "unavailable";
      readonly reason: "ambiguous_overload" | "rest_parameter" | "unresolved";
      readonly declarationText?: string;
      readonly typeNodeText?: string;
    }
  | { readonly kind: "absent"; readonly reason: "arity_mismatch" | "unsupported_context" }
  | { readonly kind: "not_applicable" };

export type ExpectedObjectPropertySlot =
  | { readonly kind: "exact"; readonly declarationText: string; readonly typeNodeText?: string }
  | { readonly kind: "unavailable"; readonly reason: "nested_path" | "unresolved" }
  | { readonly kind: "absent"; readonly reason: "dynamic_key" | "interprocedural_flow" | "unsupported_context" }
  | { readonly kind: "not_applicable" };

export type ExpectedJsxPropSlot =
  | {
      readonly kind: "exact";
      readonly propDeclarationText: string;
      readonly componentDeclarationText: string;
      readonly typeNodeText?: string;
    }
  | { readonly kind: "absent"; readonly reason: "namespace_or_member_jsx" | "unresolved" }
  | { readonly kind: "not_applicable" };

export interface ExtractorRowOracle {
  readonly sourceFiles: readonly WideningFixtureFile[];
  readonly entryFilePath?: string;
  readonly selectedExpression: string;
  readonly selectedExpressionOccurrence?: number;
  readonly expectedEvidence?: false;
  readonly expectedArgumentIndex?: number;
  readonly expectedParameterSlot?: ExpectedParameterSlot;
  readonly expectedObjectPropertySlot?: ExpectedObjectPropertySlot;
  readonly expectedJsxPropSlot?: ExpectedJsxPropSlot;
  readonly expectedParameterDeclarationText?: string;
  readonly expectedRestParameterDeclarationText?: string;
  readonly expectedOwnerTypeNodeText?: string;
  readonly expectedLeafTypeNodeText?: string;
  readonly expectedOwnerDeclarationOrigin?: DeclarationOrigin;
  readonly expectedLeafDeclarationOrigin?: DeclarationOrigin;
  readonly expectedPropertyName?: string;
  readonly expectedJsxPropName?: string;
  readonly expectedJsxTagText?: string;
  readonly expectedCalleeDeclarationText?: string;
  readonly expectedComponentDeclarationOrigin?: DeclarationOrigin;
}

export const jsxPrelude = `
  declare namespace JSX {
    interface IntrinsicElements {
      [name: string]: any;
    }
  }
`;

export const entry = (source: string): readonly WideningFixtureFile[] => [{ path: "sample.tsx", source }];

export const callOracle = (parameterType: string, selectedType = "string"): ExtractorRowOracle => ({
  sourceFiles: entry(
    `declare const selected: ${selectedType}; declare function accept(value: ${parameterType}): void; accept(selected);`,
  ),
  selectedExpression: "selected",
  expectedArgumentIndex: 0,
  expectedParameterSlot: { kind: "exact", declarationText: `value: ${parameterType}`, typeNodeText: parameterType },
  expectedParameterDeclarationText: `value: ${parameterType}`,
  expectedOwnerTypeNodeText: parameterType,
  expectedLeafTypeNodeText: parameterType,
  expectedOwnerDeclarationOrigin: "entry",
  expectedLeafDeclarationOrigin: "entry",
  expectedCalleeDeclarationText: `declare function accept(value: ${parameterType}): void;`,
});

export const objectOracle = (propertyType: string, selectedType = "string"): ExtractorRowOracle => ({
  sourceFiles: entry(
    `declare const selected: ${selectedType}; declare function accept(options: { role: ${propertyType} }): void; accept({ role: selected });`,
  ),
  selectedExpression: "selected",
  expectedArgumentIndex: 0,
  expectedParameterDeclarationText: `options: { role: ${propertyType} }`,
  expectedOwnerTypeNodeText: `{ role: ${propertyType} }`,
  expectedLeafTypeNodeText: propertyType,
  expectedOwnerDeclarationOrigin: "entry",
  expectedLeafDeclarationOrigin: "entry",
  expectedPropertyName: "role",
  expectedObjectPropertySlot: { kind: "exact", declarationText: `role: ${propertyType}`, typeNodeText: propertyType },
  expectedCalleeDeclarationText: `declare function accept(options: { role: ${propertyType} }): void;`,
});

export const jsxOracle = (propType: string, tagText = "Component"): ExtractorRowOracle => ({
  sourceFiles: entry(
    `${jsxPrelude} declare const selected: string; declare function Component(props: { value: ${propType} }): any; <${tagText} value={selected} />;`,
  ),
  selectedExpression: "selected",
  expectedOwnerTypeNodeText: propType,
  expectedLeafTypeNodeText: propType,
  expectedOwnerDeclarationOrigin: "entry",
  expectedLeafDeclarationOrigin: "entry",
  expectedJsxPropName: "value",
  expectedJsxTagText: tagText,
  expectedJsxPropSlot:
    tagText === "Component"
      ? {
          kind: "exact",
          propDeclarationText: `value: ${propType}`,
          componentDeclarationText: `declare function Component(props: { value: ${propType} }): any;`,
          typeNodeText: propType,
        }
      : { kind: "absent", reason: "namespace_or_member_jsx" },
  expectedComponentDeclarationOrigin: tagText === "Component" ? "entry" : undefined,
});
