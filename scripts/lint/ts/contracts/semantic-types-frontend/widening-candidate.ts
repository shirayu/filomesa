import type ts from "@typescript/typescript6";
import type {
  ContextualTarget,
  DestinationEvidence,
  ExpressionWideningAnalysisResult,
  ExpressionWideningCandidate,
  ExpressionWideningScanContext,
  TargetOrigin,
} from "./widening";
import { classifyTargetOrigin } from "./widening-classifier";
import { destinationEvidenceForExpression } from "./widening-extractor";
import { boundaryMetadataForTrustedEvidence } from "./widening-metadata";

const targetForEvidence = (evidence: DestinationEvidence): ContextualTarget => {
  if (evidence.source === "call_argument" || evidence.source === "spread_to_rest_argument") {
    const slot = evidence.parameterSlot;
    const hasTarget = slot.kind === "exact_parameter_slot" || slot.kind === "unavailable_parameter_slot";
    return {
      source: evidence.source,
      type: evidence.targetType,
      typeNode: hasTarget ? slot.parameterTypeNode : undefined,
      declaration: hasTarget ? slot.parameterDeclaration : undefined,
    };
  }
  if (evidence.source === "object_property") {
    return {
      source: evidence.source,
      type: evidence.targetType,
      typeNode: evidence.leafEvidence?.typeNode,
      declaration: evidence.leafEvidence?.declaration,
    };
  }
  if (evidence.source === "jsx_prop") {
    const slot = evidence.propSlot;
    return {
      source: evidence.source,
      type: evidence.targetType,
      typeNode: slot.kind === "exact_jsx_prop_slot" ? slot.propTypeNode : undefined,
      declaration: slot.kind === "exact_jsx_prop_slot" ? slot.propDeclaration : undefined,
    };
  }
  return {
    source: evidence.source,
    type: evidence.targetType,
    typeNode: evidence.leafTypeNode,
    declaration: evidence.leafDeclaration,
  };
};

const requiresBoundaryMetadata = (evidence: DestinationEvidence): boolean =>
  evidence.source === "call_argument" ||
  evidence.source === "spread_to_rest_argument" ||
  evidence.source === "object_property" ||
  evidence.source === "jsx_prop";

export const candidateForTrustedEvidence = (
  evidence: DestinationEvidence,
  targetOrigin: Extract<TargetOrigin, { readonly kind: "trusted" }>,
): ExpressionWideningCandidate | undefined => {
  const boundaryMetadata = boundaryMetadataForTrustedEvidence(evidence, targetOrigin);
  if (requiresBoundaryMetadata(evidence) !== Boolean(boundaryMetadata)) return undefined;
  if (evidence.source === "object_property" && boundaryMetadata?.kind === "exact" && !targetOrigin.candidateEvidence) {
    return undefined;
  }
  return {
    expression: evidence.expression,
    label: evidence.expression.getText(),
    target: targetForEvidence(evidence),
    origin: targetOrigin.origin,
    ...(boundaryMetadata ? { boundaryMetadata } : {}),
    ...(targetOrigin.candidateEvidence ? { evidence: targetOrigin.candidateEvidence } : {}),
  };
};

export const expressionWideningAnalysisForExpression = (
  expression: ts.Expression,
  context: ExpressionWideningScanContext,
): ExpressionWideningAnalysisResult => {
  const evidence = destinationEvidenceForExpression(expression, context);
  if (!evidence) return { kind: "none" };
  const targetOrigin = classifyTargetOrigin(evidence, context);
  if (targetOrigin.kind === "rejected") return { kind: "rejected", evidence, targetOrigin };
  const candidate = candidateForTrustedEvidence(evidence, targetOrigin);
  return candidate ? { kind: "candidate", candidate } : { kind: "none" };
};
