import type {
  BoundaryMetadataResult,
  DestinationEvidence,
  ExactBoundaryCandidateMetadata,
  FunctionParameterEvidence,
  JsxPropEvidence,
  ObjectPropertyEvidence,
  SpreadToRestEvidence,
  TargetOrigin,
} from "./widening";

const exactCallParameterMetadata = (
  evidence: FunctionParameterEvidence,
): Extract<ExactBoundaryCandidateMetadata, { readonly kind: "call_parameter" }> | undefined => {
  if (evidence.parameterSlot.kind !== "exact_parameter_slot") return undefined;
  return {
    kind: "call_parameter",
    callExpression: evidence.callExpression,
    argumentIndex: evidence.argumentIndex,
    parameterName: evidence.parameterSlot.parameterName,
    parameterDeclaration: evidence.parameterSlot.parameterDeclaration,
    calleeDeclaration: evidence.calleeDeclaration,
  };
};

const exactObjectPropertyMetadata = (
  evidence: ObjectPropertyEvidence,
): Extract<ExactBoundaryCandidateMetadata, { readonly kind: "object_property" }> | undefined => {
  if (evidence.propertySlot.kind !== "exact_object_property_slot" || !evidence.propertyName) return undefined;
  return {
    kind: "object_property",
    objectProperty: evidence.objectProperty,
    propertyName: evidence.propertyName,
    propertyDeclaration: evidence.propertySlot.propertyDeclaration,
    containingCallExpression: evidence.containingCallExpression,
    argumentIndex: evidence.argumentIndex,
    parameterDeclaration: evidence.parameterDeclaration,
    calleeDeclaration: evidence.calleeDeclaration,
  };
};

const exactJsxPropMetadata = (
  evidence: JsxPropEvidence,
): Extract<ExactBoundaryCandidateMetadata, { readonly kind: "jsx_prop" }> | undefined => {
  if (evidence.propSlot.kind !== "exact_jsx_prop_slot") return undefined;
  return {
    kind: "jsx_prop",
    jsxAttribute: evidence.jsxAttribute,
    propName: evidence.propName,
    propDeclaration: evidence.propSlot.propDeclaration,
    componentDeclaration: evidence.propSlot.componentDeclaration,
  };
};

const callBoundaryMetadata = (evidence: FunctionParameterEvidence): BoundaryMetadataResult | undefined => {
  const exact = exactCallParameterMetadata(evidence);
  if (exact) return { kind: "exact", metadata: exact };
  if (
    evidence.parameterSlot.kind === "unavailable_parameter_slot" &&
    evidence.parameterSlot.reason === "ambiguous_overload"
  ) {
    return { kind: "unavailable", reason: "ambiguous_overload" };
  }
  return undefined;
};

const spreadBoundaryMetadata = (evidence: SpreadToRestEvidence): BoundaryMetadataResult | undefined =>
  evidence.parameterSlot.kind === "unavailable_parameter_slot" && evidence.parameterSlot.reason === "rest_parameter"
    ? { kind: "unavailable", reason: "rest_parameter" }
    : undefined;

const objectBoundaryMetadata = (evidence: ObjectPropertyEvidence): BoundaryMetadataResult | undefined => {
  const exact = exactObjectPropertyMetadata(evidence);
  if (exact) return { kind: "exact", metadata: exact };
  if (evidence.propertySlot.kind === "unavailable_object_property_slot") {
    return { kind: "unavailable", reason: evidence.propertySlot.reason };
  }
  return undefined;
};

export const boundaryMetadataForTrustedEvidence = (
  evidence: DestinationEvidence,
  targetOrigin: TargetOrigin,
): BoundaryMetadataResult | undefined => {
  if (targetOrigin.kind !== "trusted") return undefined;
  switch (evidence.source) {
    case "call_argument":
      return callBoundaryMetadata(evidence);
    case "spread_to_rest_argument":
      return spreadBoundaryMetadata(evidence);
    case "object_property":
      return objectBoundaryMetadata(evidence);
    case "jsx_prop": {
      const exact = exactJsxPropMetadata(evidence);
      return exact ? { kind: "exact", metadata: exact } : undefined;
    }
    default:
      return undefined;
  }
};
