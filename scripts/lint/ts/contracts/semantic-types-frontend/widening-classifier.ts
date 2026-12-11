import ts from "@typescript/typescript6";
import type { TargetRejectionReason } from "../closed-contract-widening/contracts.gen";
import type { DestinationEvidence, ExpressionWideningScanContext, TargetOrigin, TrustedTargetOrigin } from "./widening";
import { trustedCandidateEvidenceForObject } from "./widening-classifier-candidate-evidence";
import { hasConditionalAliasGraphInNode } from "./widening-classifier-graph";
import { symbolDeclarationForTypeReference } from "./widening-classifier-symbols";
import { type TrustedTargetProof, trustedProofForNode } from "./widening-classifier-trusted-proof";

const rejected = (reason: TargetRejectionReason): TargetOrigin => ({ kind: "rejected", reason });

const trustedOriginFromProof = (proof: TrustedTargetProof): TargetOrigin => ({
  kind: "trusted",
  origin: proof.origin,
});

const typeNodeForEvidence = (evidence: DestinationEvidence): ts.TypeNode | undefined => {
  if (evidence.source === "call_argument" || evidence.source === "spread_to_rest_argument") {
    return evidence.parameterSlot.kind === "exact_parameter_slot" ||
      evidence.parameterSlot.kind === "unavailable_parameter_slot"
      ? evidence.parameterSlot.parameterTypeNode
      : undefined;
  }
  if (evidence.source === "object_property") return evidence.leafEvidence?.typeNode;
  if (evidence.source === "jsx_prop") {
    return evidence.propSlot.kind === "exact_jsx_prop_slot" ? evidence.propSlot.propTypeNode : undefined;
  }
  return evidence.leafTypeNode ?? evidence.ownerTypeNode;
};

const targetNodeForOwnerEvidence = (evidence: DestinationEvidence): ts.TypeNode | undefined => {
  if (evidence.source === "object_property") return evidence.ownerEvidence?.typeNode;
  return undefined;
};

const typeParameterDeclarationForTypeReference = (
  node: ts.TypeReferenceNode,
  checker: ts.TypeChecker,
): ts.TypeParameterDeclaration | undefined => {
  const declaration = symbolDeclarationForTypeReference(node, checker);
  return declaration && ts.isTypeParameterDeclaration(declaration) ? declaration : undefined;
};

const BUILTIN_UTILITY_TYPE_NAME_CANDIDATES = new Set([
  "Awaited",
  "ConstructorParameters",
  "Exclude",
  "Extract",
  "InstanceType",
  "NonNullable",
  "Omit",
  "Parameters",
  "Partial",
  "Pick",
  "Readonly",
  "Record",
  "Required",
  "ReturnType",
  "ThisParameterType",
  "ThisType",
  "Uppercase",
  "Lowercase",
  "Capitalize",
  "Uncapitalize",
]);

/**
 * The name list above is only a cheap pre-filter for candidate narrowing; it must not be the
 * final provenance answer, since a user-defined local type can share a name with a TS-standard-lib
 * utility type. The final determination resolves the type reference's declaration (reusing the
 * same alias-unwrap path as `symbolDeclarationForTypeReference`) and checks
 * `program.isSourceFileDefaultLibrary()` on that declaration's source file, which is the sole
 * source of truth for "this is actually the stdlib utility type". If the symbol/declaration
 * cannot be resolved, this returns false (not builtin) rather than defaulting to true.
 */
const isBuiltinUtilityType = (node: ts.TypeReferenceNode, checker: ts.TypeChecker, program: ts.Program): boolean => {
  const name = node.typeName.getText();
  if (!BUILTIN_UTILITY_TYPE_NAME_CANDIDATES.has(name)) return false;
  const declaration = symbolDeclarationForTypeReference(node, checker);
  if (!declaration) return false;
  return program.isSourceFileDefaultLibrary(declaration.getSourceFile());
};

const hasTypeParameterInNode = (node: ts.Node | undefined, checker: ts.TypeChecker): boolean => {
  if (!node) return false;
  let found = false;
  const visit = (current: ts.Node): void => {
    if (found) return;
    if (ts.isTypeReferenceNode(current) && typeParameterDeclarationForTypeReference(current, checker)) {
      found = true;
      return;
    }
    ts.forEachChild(current, visit);
  };
  visit(node);
  return found;
};

const classifyTypeParameterReference = (
  node: ts.TypeReferenceNode,
  checker: ts.TypeChecker,
): TargetOrigin | undefined => {
  const typeParameter = typeParameterDeclarationForTypeReference(node, checker);
  if (!typeParameter) return undefined;
  return rejected(typeParameter.constraint ? "constraint_derived_target" : "generic_type_parameter");
};

const classifyReadonlyContainer = (node: ts.TypeNode, checker: ts.TypeChecker): TargetOrigin | undefined => {
  if (ts.isTypeOperatorNode(node) && node.operator === ts.SyntaxKind.ReadonlyKeyword) {
    const target = node.type;
    if (ts.isTupleTypeNode(target) || ts.isArrayTypeNode(target)) {
      return hasTypeParameterInNode(target, checker)
        ? rejected("generic_readonly_array_target")
        : rejected("future_direct_concrete_container_target");
    }
  }
  return undefined;
};

const classifyTypeReferenceContainer = (
  node: ts.TypeReferenceNode,
  checker: ts.TypeChecker,
): TargetOrigin | undefined => {
  const name = node.typeName.getText();
  if (name !== "Array" && name !== "ReadonlyArray") return undefined;
  if (node.typeArguments?.some((argument) => hasTypeParameterInNode(argument, checker))) {
    return rejected(name === "ReadonlyArray" ? "generic_readonly_array_target" : "generic_array_target");
  }
  return rejected("future_direct_concrete_container_target");
};

const classifyContainer = (node: ts.TypeNode, checker: ts.TypeChecker): TargetOrigin | undefined => {
  if (ts.isParenthesizedTypeNode(node)) return classifyContainer(node.type, checker);
  const readonlyContainer = classifyReadonlyContainer(node, checker);
  if (readonlyContainer) return readonlyContainer;
  if (ts.isArrayTypeNode(node)) {
    return hasTypeParameterInNode(node.elementType, checker)
      ? rejected("generic_array_target")
      : rejected("future_direct_concrete_container_target");
  }
  if (ts.isTupleTypeNode(node)) return rejected("future_direct_concrete_container_target");
  if (!ts.isTypeReferenceNode(node)) return undefined;
  return classifyTypeReferenceContainer(node, checker);
};

const classifyAliasDeclaration = (
  declaration: ts.TypeAliasDeclaration,
  node: ts.TypeReferenceNode,
  checker: ts.TypeChecker,
  program: ts.Program,
): TargetOrigin => {
  if (isBuiltinUtilityType(node, checker, program)) return rejected("future_utility_type_graph");

  const target = declaration.type;
  if (!declaration.typeParameters?.length)
    return classifyNonGenericAliasTarget(target, checker, program, new Set([declaration]));
  return classifyGenericAliasTarget(target, checker);
};

const classifyGenericAliasTarget = (target: ts.TypeNode, checker: ts.TypeChecker): TargetOrigin => {
  if (ts.isParenthesizedTypeNode(target)) return classifyGenericAliasTarget(target.type, checker);
  const container = classifyContainer(target, checker);
  if (container) return container;
  if (ts.isConditionalTypeNode(target)) return rejected("future_conditional_alias_graph");
  if (ts.isMappedTypeNode(target)) return rejected("future_mapped_type_graph");
  if (ts.isIndexedAccessTypeNode(target)) return rejected("future_indexed_access_graph");
  if (ts.isTypeReferenceNode(target)) {
    if (typeParameterDeclarationForTypeReference(target, checker)) return rejected("future_generic_alias_graph");
    const nested = symbolDeclarationForTypeReference(target, checker);
    if (nested && ts.isTypeAliasDeclaration(nested) && ts.isConditionalTypeNode(nested.type)) {
      return rejected("future_wrapped_conditional_alias_graph");
    }
    return rejected("future_wrapped_generic_alias_graph");
  }
  if (ts.isUnionTypeNode(target) && target.types.some((part) => ts.isTypeReferenceNode(part))) {
    return rejected("future_wrapped_generic_alias_graph");
  }
  return rejected("future_generic_alias_graph");
};

const classifyWrappedAliasRejection = (origin: TargetOrigin): TargetOrigin => {
  if (origin.kind === "trusted") return trustedOriginFromProof({ origin: "non_generic_alias" });
  if (origin.reason === "future_conditional_alias_graph") return rejected("future_wrapped_conditional_alias_graph");
  if (origin.reason === "future_generic_alias_graph") return rejected("future_wrapped_generic_alias_graph");
  return origin;
};

const classifyNonGenericAliasReference = (
  node: ts.TypeReferenceNode,
  checker: ts.TypeChecker,
  program: ts.Program,
  seenAliases: Set<ts.TypeAliasDeclaration>,
): TargetOrigin => {
  if (isBuiltinUtilityType(node, checker, program)) return rejected("future_utility_type_graph");
  const typeParameter = classifyTypeParameterReference(node, checker);
  if (typeParameter) return typeParameter;
  const declaration = symbolDeclarationForTypeReference(node, checker);
  if (!declaration) return rejected("unresolved");
  if (ts.isInterfaceDeclaration(declaration) || ts.isClassDeclaration(declaration))
    return rejected("unsupported_context");
  if (!ts.isTypeAliasDeclaration(declaration)) return rejected("unresolved");
  if (seenAliases.has(declaration)) return rejected("future_wrapped_generic_alias_graph");
  if (declaration.typeParameters?.length)
    return classifyWrappedAliasRejection(classifyGenericAliasTarget(declaration.type, checker));
  return classifyWrappedAliasRejection(
    classifyNonGenericAliasTarget(declaration.type, checker, program, new Set([...seenAliases, declaration])),
  );
};

const classifyNonGenericAliasTarget = (
  target: ts.TypeNode,
  checker: ts.TypeChecker,
  program: ts.Program,
  seenAliases: Set<ts.TypeAliasDeclaration>,
): TargetOrigin => {
  const proof = trustedProofForNode(target, checker, "non_generic_alias", seenAliases);
  if (proof) return trustedOriginFromProof(proof);

  if (ts.isParenthesizedTypeNode(target))
    return classifyNonGenericAliasTarget(target.type, checker, program, seenAliases);
  const container = classifyContainer(target, checker);
  if (container) return container;
  if (ts.isIndexedAccessTypeNode(target)) {
    if (ts.isTypeReferenceNode(target.objectType) && isBuiltinUtilityType(target.objectType, checker, program)) {
      return rejected("future_utility_type_graph");
    }
    return rejected("future_indexed_access_graph");
  }
  if (ts.isConditionalTypeNode(target)) return rejected("future_conditional_alias_graph");
  if (ts.isMappedTypeNode(target)) return rejected("future_mapped_type_graph");
  if (ts.isUnionTypeNode(target)) {
    return rejected("future_wrapped_generic_alias_graph");
  }
  if (ts.isTypeReferenceNode(target)) return classifyNonGenericAliasReference(target, checker, program, seenAliases);
  if (hasTypeParameterInNode(target, checker)) return rejected("generic_type_parameter");
  return rejected("unsupported_context");
};

const classifyMissingTypeNode = (evidence: DestinationEvidence): TargetOrigin => {
  if (evidence.source === "callback_return") return rejected("future_inference_derived_callback");
  return rejected("unresolved");
};

const classifyIndexedAccess = (
  node: ts.IndexedAccessTypeNode,
  evidence: DestinationEvidence,
  checker: ts.TypeChecker,
  program: ts.Program,
): TargetOrigin => {
  if (evidence.source === "jsx_prop") return rejected("future_component_props_graph");
  if (ts.isTypeReferenceNode(node.objectType)) {
    const declaration = symbolDeclarationForTypeReference(node.objectType, checker);
    if (!declaration || !ts.isTypeAliasDeclaration(declaration)) return rejected("future_indexed_access_graph");
    if (isBuiltinUtilityType(node.objectType, checker, program)) return rejected("future_utility_type_graph");
  }
  return rejected("future_indexed_access_graph");
};

const classifyTypeReference = (
  node: ts.TypeReferenceNode,
  checker: ts.TypeChecker,
  program: ts.Program,
): TargetOrigin | undefined => {
  const proof = trustedProofForNode(node, checker, "direct", new Set());
  if (proof) return trustedOriginFromProof(proof);

  const typeParameter = classifyTypeParameterReference(node, checker);
  if (typeParameter) return typeParameter;
  const declaration = symbolDeclarationForTypeReference(node, checker);
  if (!declaration) return rejected("unresolved");
  if (ts.isInterfaceDeclaration(declaration) || ts.isClassDeclaration(declaration))
    return rejected("unsupported_context");
  if (ts.isTypeAliasDeclaration(declaration)) return classifyAliasDeclaration(declaration, node, checker, program);
  return undefined;
};

const classifyKnownTypeNodeShape = (
  node: ts.TypeNode,
  evidence: DestinationEvidence,
  checker: ts.TypeChecker,
  program: ts.Program,
): TargetOrigin | undefined => {
  if (ts.isParenthesizedTypeNode(node)) return classifyKnownTypeNodeShape(node.type, evidence, checker, program);
  const container = classifyContainer(node, checker);
  if (container) return container;
  if (ts.isIndexedAccessTypeNode(node)) return classifyIndexedAccess(node, evidence, checker, program);
  if (ts.isConditionalTypeNode(node)) return rejected("future_conditional_alias_graph");
  if (ts.isMappedTypeNode(node)) return rejected("future_mapped_type_graph");
  const proof = trustedProofForNode(node, checker, "direct", new Set());
  if (proof) return trustedOriginFromProof(proof);
  if (ts.isUnionTypeNode(node)) return rejected("unsupported_context");
  if (ts.isTypeReferenceNode(node)) return classifyTypeReference(node, checker, program);
  return undefined;
};

const classifyTypeNode = (
  node: ts.TypeNode | undefined,
  evidence: DestinationEvidence,
  checker: ts.TypeChecker,
  program: ts.Program,
): TargetOrigin => {
  if (!node) return classifyMissingTypeNode(evidence);
  const knownShape = classifyKnownTypeNodeShape(node, evidence, checker, program);
  if (knownShape) return knownShape;
  if (hasTypeParameterInNode(node, checker)) return rejected("generic_type_parameter");
  return rejected("unsupported_context");
};

const slotRejection = (evidence: DestinationEvidence): TargetOrigin | undefined => {
  if (
    (evidence.source === "call_argument" || evidence.source === "spread_to_rest_argument") &&
    evidence.parameterSlot.kind === "no_parameter_slot"
  ) {
    return rejected("unsupported_context");
  }
  if (evidence.source === "object_property" && evidence.propertySlot.kind === "no_object_property_slot") {
    return rejected(
      evidence.propertySlot.reason === "dynamic_key"
        ? "dynamic_key"
        : evidence.propertySlot.reason === "interprocedural_flow"
          ? "interprocedural_flow"
          : "unsupported_context",
    );
  }
  if (evidence.source === "jsx_prop" && evidence.propSlot.kind === "no_jsx_prop_slot") {
    return rejected(evidence.propSlot.reason === "namespace_or_member_jsx" ? "namespace_or_member_jsx" : "unresolved");
  }
  return undefined;
};

const objectOwnerRejection = (evidence: DestinationEvidence, checker: ts.TypeChecker): TargetOrigin | undefined => {
  if (evidence.source !== "object_property") return undefined;
  const ownerTypeNode = targetNodeForOwnerEvidence(evidence);
  if (!ownerTypeNode) return undefined;
  if (hasTypeParameterInNode(ownerTypeNode, checker) && hasConditionalAliasGraphInNode(ownerTypeNode, checker)) {
    return rejected("future_conditional_owner_object_graph");
  }
  if (hasTypeParameterInNode(ownerTypeNode, checker)) {
    const expressionType = checker.getTypeAtLocation(evidence.expression);
    return expressionType.isTypeParameter()
      ? rejected("generic_object_property")
      : rejected("future_generic_owner_object_graph");
  }
  return undefined;
};

const callbackRejection = (evidence: DestinationEvidence, checker: ts.TypeChecker): TargetOrigin | undefined => {
  if (evidence.source !== "callback_return") return undefined;
  if (!evidence.leafTypeNode) {
    return checker.getTypeAtLocation(evidence.expression).isTypeParameter()
      ? rejected("generic_callback_return")
      : rejected("future_inference_derived_callback");
  }
  if (hasTypeParameterInNode(evidence.leafTypeNode, checker)) return rejected("generic_callback_return");
  return undefined;
};

export const classifyTargetOrigin = (
  evidence: DestinationEvidence,
  context: ExpressionWideningScanContext,
): TargetOrigin => {
  const { checker, program } = context;
  if (
    evidence.source === "call_argument" &&
    evidence.parameterSlot.kind === "unavailable_parameter_slot" &&
    evidence.parameterSlot.reason === "ambiguous_overload"
  ) {
    return trustedOriginFromProof({ origin: "direct" });
  }
  if (
    evidence.source === "spread_to_rest_argument" &&
    evidence.parameterSlot.kind === "unavailable_parameter_slot" &&
    evidence.parameterSlot.reason === "rest_parameter"
  ) {
    return trustedOriginFromProof({ origin: "direct" });
  }
  const targetOrigin =
    slotRejection(evidence) ??
    callbackRejection(evidence, checker) ??
    objectOwnerRejection(evidence, checker) ??
    classifyTypeNode(typeNodeForEvidence(evidence), evidence, checker, program);
  if (targetOrigin.kind === "rejected") return targetOrigin;
  const candidateEvidence = trustedCandidateEvidenceForObject(evidence, targetOrigin.origin, checker);
  return { ...targetOrigin, ...(candidateEvidence ? { candidateEvidence } : {}) };
};

export const trustedOriginForEvidence = (
  evidence: DestinationEvidence,
  context: ExpressionWideningScanContext,
): TrustedTargetOrigin | undefined => {
  const origin = classifyTargetOrigin(evidence, context);
  return origin.kind === "trusted" ? origin.origin : undefined;
};
