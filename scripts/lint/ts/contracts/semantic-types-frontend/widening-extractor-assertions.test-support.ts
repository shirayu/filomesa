import path from "node:path";
import type ts from "@typescript/typescript6";
import { expect } from "vitest";
import type { SupportedCandidateContract } from "../closed-contract-widening/inventory-schema";
import type { DestinationEvidence } from "./widening";
import type { DeclarationOrigin, ExtractorRowOracle } from "./widening-extractor-oracle-builders.test-support";

export type ExpectedOracleField = Extract<keyof ExtractorRowOracle, `expected${string}`>;

export interface AssertionContext {
  readonly consumedExpectedFields: Set<ExpectedOracleField>;
  readonly entryFilePath: string;
}

export const consumeExpectedField = (
  context: AssertionContext,
  oracle: ExtractorRowOracle,
  field: ExpectedOracleField,
): void => {
  if (oracle[field] !== undefined) context.consumedExpectedFields.add(field);
};

const assertTypeNodeText = (
  actual: ts.TypeNode | undefined,
  oracle: ExtractorRowOracle,
  field: Extract<ExpectedOracleField, "expectedOwnerTypeNodeText" | "expectedLeafTypeNodeText">,
  context: AssertionContext,
): void => {
  const expected = oracle[field];
  if (expected === undefined) return;
  consumeExpectedField(context, oracle, field);
  expect(actual?.getText()).toBe(expected);
};

const assertDeclarationOrigin = (
  declaration: ts.Declaration | undefined,
  oracle: ExtractorRowOracle,
  field: Extract<ExpectedOracleField, "expectedOwnerDeclarationOrigin" | "expectedLeafDeclarationOrigin">,
  context: AssertionContext,
): void => {
  const expected = oracle[field];
  if (expected === undefined) return;
  consumeExpectedField(context, oracle, field);
  assertDeclarationOriginValue(declaration, expected, context);
};

const assertText = (
  actual: ts.Node | undefined,
  oracle: ExtractorRowOracle,
  field: Extract<
    ExpectedOracleField,
    "expectedParameterDeclarationText" | "expectedRestParameterDeclarationText" | "expectedCalleeDeclarationText"
  >,
  context: AssertionContext,
): void => {
  const expected = oracle[field];
  if (expected === undefined) return;
  consumeExpectedField(context, oracle, field);
  expect(actual?.getText()).toBe(expected);
};

const assertDeclarationOriginValue = (
  declaration: ts.Declaration | undefined,
  expected: DeclarationOrigin,
  context: AssertionContext,
): void => {
  expect(declaration).toBeDefined();
  if (!declaration) return;
  const basename = path.basename(declaration.getSourceFile().fileName);
  expect(basename === path.basename(context.entryFilePath) ? "entry" : "imported").toBe(expected);
};

const assertOptionalText = (actual: ts.Node | undefined, expected: string | undefined): void => {
  if (expected === undefined) return;
  expect(actual?.getText()).toBe(expected);
};

const assertParameterSlot = (
  evidence: Extract<DestinationEvidence, { readonly source: "call_argument" | "spread_to_rest_argument" }>,
  oracle: ExtractorRowOracle,
  context: AssertionContext,
): void => {
  const expected = oracle.expectedParameterSlot;
  expect(expected).toBeDefined();
  if (!expected) return;
  consumeExpectedField(context, oracle, "expectedParameterSlot");
  const { parameterSlot } = evidence;
  if (expected.kind === "not_applicable") {
    throw new Error(`parameter slot must be applicable for ${evidence.source}`);
  }
  if (expected.kind === "exact") {
    expect(parameterSlot.kind).toBe("exact_parameter_slot");
    if (parameterSlot.kind !== "exact_parameter_slot") return;
    expect(parameterSlot.parameterDeclaration.getText()).toBe(expected.declarationText);
    if (expected.typeNodeText !== undefined) {
      expect(parameterSlot.parameterTypeNode?.getText()).toBe(expected.typeNodeText);
    }
    return;
  }
  if (expected.kind === "unavailable") {
    expect(parameterSlot.kind).toBe("unavailable_parameter_slot");
    if (parameterSlot.kind !== "unavailable_parameter_slot") return;
    expect(parameterSlot.reason).toBe(expected.reason);
    assertOptionalText(parameterSlot.parameterDeclaration, expected.declarationText);
    assertOptionalText(parameterSlot.parameterTypeNode, expected.typeNodeText);
    if (expected.declarationText === undefined) {
      expect(parameterSlot.parameterDeclaration).toBeUndefined();
      expect(parameterSlot.parameterTypeNode).toBeUndefined();
    }
    return;
  }
  expect(parameterSlot.kind).toBe("no_parameter_slot");
  if (parameterSlot.kind !== "no_parameter_slot") return;
  expect(parameterSlot.reason).toBe(expected.reason);
};

const assertObjectPropertySlot = (
  evidence: Extract<DestinationEvidence, { readonly source: "object_property" }>,
  oracle: ExtractorRowOracle,
  context: AssertionContext,
): void => {
  const expected = oracle.expectedObjectPropertySlot;
  expect(expected).toBeDefined();
  if (!expected) return;
  consumeExpectedField(context, oracle, "expectedObjectPropertySlot");
  const { propertySlot } = evidence;
  if (expected.kind === "not_applicable") {
    throw new Error("object property slot must be applicable for object_property");
  }
  if (expected.kind === "exact") {
    expect(propertySlot.kind).toBe("exact_object_property_slot");
    if (propertySlot.kind !== "exact_object_property_slot") return;
    expect(propertySlot.propertyDeclaration.getText()).toBe(expected.declarationText);
    if (expected.typeNodeText !== undefined) {
      expect(propertySlot.propertyTypeNode?.getText()).toBe(expected.typeNodeText);
    }
    return;
  }
  if (expected.kind === "unavailable") {
    expect(propertySlot.kind).toBe("unavailable_object_property_slot");
    if (propertySlot.kind !== "unavailable_object_property_slot") return;
    expect(propertySlot.reason).toBe(expected.reason);
    return;
  }
  expect(propertySlot.kind).toBe("no_object_property_slot");
  if (propertySlot.kind !== "no_object_property_slot") return;
  expect(propertySlot.reason).toBe(expected.reason);
};

const assertJsxPropSlot = (
  evidence: Extract<DestinationEvidence, { readonly source: "jsx_prop" }>,
  oracle: ExtractorRowOracle,
  context: AssertionContext,
): void => {
  const expected = oracle.expectedJsxPropSlot;
  expect(expected).toBeDefined();
  if (!expected) return;
  consumeExpectedField(context, oracle, "expectedJsxPropSlot");
  const { propSlot } = evidence;
  if (expected.kind === "not_applicable") {
    throw new Error("JSX prop slot must be applicable for jsx_prop");
  }
  if (expected.kind === "exact") {
    expect(propSlot.kind).toBe("exact_jsx_prop_slot");
    if (propSlot.kind !== "exact_jsx_prop_slot") return;
    expect(propSlot.propDeclaration.getText()).toBe(expected.propDeclarationText);
    expect(propSlot.componentDeclaration.getText()).toBe(expected.componentDeclarationText);
    if (expected.typeNodeText !== undefined) expect(propSlot.propTypeNode?.getText()).toBe(expected.typeNodeText);
    return;
  }
  expect(propSlot.kind).toBe("no_jsx_prop_slot");
  if (propSlot.kind !== "no_jsx_prop_slot") return;
  expect(propSlot.reason).toBe(expected.reason);
};

const assertTargetNodeEvidence = (
  evidence: DestinationEvidence,
  oracle: ExtractorRowOracle,
  context: AssertionContext,
): void => {
  if (evidence.source === "call_argument" || evidence.source === "spread_to_rest_argument") {
    const slot = evidence.parameterSlot;
    const parameterTypeNode =
      slot.kind === "exact_parameter_slot" || slot.kind === "unavailable_parameter_slot"
        ? slot.parameterTypeNode
        : undefined;
    const parameterDeclaration =
      slot.kind === "exact_parameter_slot" || slot.kind === "unavailable_parameter_slot"
        ? slot.parameterDeclaration
        : undefined;
    assertTypeNodeText(parameterTypeNode, oracle, "expectedOwnerTypeNodeText", context);
    assertTypeNodeText(parameterTypeNode, oracle, "expectedLeafTypeNodeText", context);
    assertDeclarationOrigin(parameterDeclaration, oracle, "expectedOwnerDeclarationOrigin", context);
    assertDeclarationOrigin(parameterDeclaration, oracle, "expectedLeafDeclarationOrigin", context);
    return;
  }
  if (evidence.source === "object_property") {
    assertTypeNodeText(evidence.ownerEvidence?.typeNode, oracle, "expectedOwnerTypeNodeText", context);
    assertTypeNodeText(evidence.leafEvidence?.typeNode, oracle, "expectedLeafTypeNodeText", context);
    assertDeclarationOrigin(evidence.ownerEvidence?.declaration, oracle, "expectedOwnerDeclarationOrigin", context);
    assertDeclarationOrigin(evidence.leafEvidence?.declaration, oracle, "expectedLeafDeclarationOrigin", context);
    return;
  }
  if (evidence.source === "jsx_prop") {
    const propDeclaration =
      evidence.propSlot.kind === "exact_jsx_prop_slot" ? evidence.propSlot.propDeclaration : undefined;
    const propTypeNode = evidence.propSlot.kind === "exact_jsx_prop_slot" ? evidence.propSlot.propTypeNode : undefined;
    assertTypeNodeText(propTypeNode, oracle, "expectedOwnerTypeNodeText", context);
    assertTypeNodeText(propTypeNode, oracle, "expectedLeafTypeNodeText", context);
    assertDeclarationOrigin(propDeclaration, oracle, "expectedOwnerDeclarationOrigin", context);
    assertDeclarationOrigin(propDeclaration, oracle, "expectedLeafDeclarationOrigin", context);
    return;
  }
  assertTypeNodeText(evidence.ownerTypeNode, oracle, "expectedOwnerTypeNodeText", context);
  assertTypeNodeText(evidence.leafTypeNode, oracle, "expectedLeafTypeNodeText", context);
  assertDeclarationOrigin(evidence.ownerDeclaration, oracle, "expectedOwnerDeclarationOrigin", context);
  assertDeclarationOrigin(evidence.leafDeclaration, oracle, "expectedLeafDeclarationOrigin", context);
};

const assertCallOrSpreadFields = (
  evidence: Extract<DestinationEvidence, { readonly source: "call_argument" | "spread_to_rest_argument" }>,
  oracle: ExtractorRowOracle,
  context: AssertionContext,
): void => {
  const slot = evidence.parameterSlot;
  const parameterDeclaration =
    slot.kind === "exact_parameter_slot" || slot.kind === "unavailable_parameter_slot"
      ? slot.parameterDeclaration
      : undefined;
  if (oracle.expectedArgumentIndex !== undefined) consumeExpectedField(context, oracle, "expectedArgumentIndex");
  expect(evidence.argumentIndex).toBe(oracle.expectedArgumentIndex ?? 0);
  assertParameterSlot(evidence, oracle, context);
  assertText(parameterDeclaration, oracle, "expectedParameterDeclarationText", context);
  if (evidence.source === "spread_to_rest_argument") {
    assertText(evidence.restParameterDeclaration, oracle, "expectedRestParameterDeclarationText", context);
  } else {
    assertText(evidence.calleeDeclaration, oracle, "expectedCalleeDeclarationText", context);
  }
};

const assertObjectPropertyFields = (
  evidence: Extract<DestinationEvidence, { readonly source: "object_property" }>,
  oracle: ExtractorRowOracle,
  context: AssertionContext,
): void => {
  if (oracle.expectedArgumentIndex !== undefined) {
    consumeExpectedField(context, oracle, "expectedArgumentIndex");
    expect(evidence.argumentIndex).toBe(oracle.expectedArgumentIndex);
  }
  assertText(evidence.parameterDeclaration, oracle, "expectedParameterDeclarationText", context);
  assertText(evidence.calleeDeclaration, oracle, "expectedCalleeDeclarationText", context);
  if (oracle.expectedPropertyName !== undefined) {
    consumeExpectedField(context, oracle, "expectedPropertyName");
    expect(evidence.propertyName).toBe(oracle.expectedPropertyName);
  }
  assertObjectPropertySlot(evidence, oracle, context);
};

const assertJsxPropFields = (
  evidence: Extract<DestinationEvidence, { readonly source: "jsx_prop" }>,
  oracle: ExtractorRowOracle,
  context: AssertionContext,
): void => {
  if (oracle.expectedJsxPropName !== undefined) {
    consumeExpectedField(context, oracle, "expectedJsxPropName");
    expect(evidence.propName).toBe(oracle.expectedJsxPropName);
  }
  if (oracle.expectedJsxTagText !== undefined) {
    consumeExpectedField(context, oracle, "expectedJsxTagText");
    expect(evidence.tagName.getText()).toBe(oracle.expectedJsxTagText);
  }
  if (oracle.expectedComponentDeclarationOrigin !== undefined) {
    consumeExpectedField(context, oracle, "expectedComponentDeclarationOrigin");
    const componentDeclaration =
      evidence.propSlot.kind === "exact_jsx_prop_slot" ? evidence.propSlot.componentDeclaration : undefined;
    assertDeclarationOriginValue(componentDeclaration, oracle.expectedComponentDeclarationOrigin, context);
  }
  assertJsxPropSlot(evidence, oracle, context);
};

export const assertDestinationSpecificFields = (
  evidence: DestinationEvidence,
  oracle: ExtractorRowOracle,
  context: AssertionContext,
): void => {
  assertTargetNodeEvidence(evidence, oracle, context);
  if (evidence.source === "call_argument" || evidence.source === "spread_to_rest_argument") {
    assertCallOrSpreadFields(evidence, oracle, context);
  }
  if (evidence.source === "object_property") {
    assertObjectPropertyFields(evidence, oracle, context);
  }
  if (evidence.source === "jsx_prop") {
    assertJsxPropFields(evidence, oracle, context);
  }
};

const expectedOracleFields = (oracle: ExtractorRowOracle): readonly ExpectedOracleField[] =>
  (Object.keys(oracle) as readonly (keyof ExtractorRowOracle)[]).filter(
    (field): field is ExpectedOracleField => field.startsWith("expected") && oracle[field] !== undefined,
  );

export const assertAllExpectedOracleFieldsConsumed = (oracle: ExtractorRowOracle, context: AssertionContext): void => {
  const unusedFields = expectedOracleFields(oracle).filter((field) => !context.consumedExpectedFields.has(field));
  expect(unusedFields).toEqual([]);
};

const assertNeverPayloadSource = (payloadSource: never): never => {
  throw new Error(`unsupported candidate contract payloadSource: ${String(payloadSource)}`);
};

export const assertCandidateContractHandoff = (
  evidence: DestinationEvidence,
  candidateContract: SupportedCandidateContract,
): void => {
  const { payloadSource } = candidateContract;
  switch (payloadSource) {
    case "target_type":
      expect(evidence.targetType).toBeDefined();
      return;
    case "target_type_node":
      expect(evidence).toHaveProperty("ownerTypeNode");
      expect(evidence).toHaveProperty("leafTypeNode");
      return;
    case "target_declaration":
      if (evidence.source === "call_argument") {
        expect(evidence.parameterSlot.kind).toBe("exact_parameter_slot");
        if (evidence.parameterSlot.kind === "exact_parameter_slot") {
          expect(evidence.parameterSlot.parameterDeclaration).toBeDefined();
        }
        return;
      }
      if (evidence.source === "jsx_prop") {
        expect(evidence.propSlot.kind).toBe("exact_jsx_prop_slot");
        if (evidence.propSlot.kind === "exact_jsx_prop_slot") expect(evidence.propSlot.propDeclaration).toBeDefined();
        return;
      }
      throw new Error(`unsupported target_declaration evidence source: ${evidence.source}`);
    case "owner_leaf_evidence":
      expect(evidence.source).toBe("object_property");
      if (evidence.source !== "object_property") return;
      expect(evidence.ownerEvidence?.typeNode).toBeDefined();
      expect(evidence.ownerEvidence?.declaration).toBeDefined();
      expect(evidence.leafEvidence?.typeNode).toBeDefined();
      expect(evidence.leafEvidence?.declaration).toBeDefined();
      expect(evidence.propertySlot.kind).toBe("exact_object_property_slot");
      return;
    default:
      assertNeverPayloadSource(payloadSource);
      return;
  }
};
