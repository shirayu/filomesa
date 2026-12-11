import ts from "@typescript/typescript6";
import type {
  BoundaryMetadataUnavailableReason,
  TargetRejectionReason,
} from "../closed-contract-widening/contracts.gen";

export type ContextualTargetSource =
  | "variable_initializer"
  | "assignment_rhs"
  | "return_statement"
  | "arrow_expression_body"
  | "call_argument"
  | "spread_to_rest_argument"
  | "object_property"
  | "jsx_prop"
  | "callback_return";

export interface ContextualTarget {
  readonly source: ContextualTargetSource;
  readonly type: ts.Type;
  readonly typeNode?: ts.TypeNode;
  readonly declaration?: ts.Declaration;
}

export type BoundaryCandidateMetadata =
  | {
      readonly kind: "call_parameter";
      readonly callExpression: ts.CallExpression;
      readonly argumentIndex: number;
      readonly parameterName?: string;
      readonly parameterDeclaration?: ts.Declaration;
      readonly calleeDeclaration?: ts.Declaration;
    }
  | {
      readonly kind: "object_property";
      readonly objectProperty: ts.PropertyAssignment | ts.ShorthandPropertyAssignment;
      readonly propertyName: string;
      readonly propertyDeclaration?: ts.Declaration;
      readonly containingCallExpression?: ts.CallExpression;
      readonly argumentIndex?: number;
      readonly parameterName?: string;
      readonly parameterDeclaration?: ts.Declaration;
      readonly calleeDeclaration?: ts.Declaration;
    }
  | {
      readonly kind: "jsx_prop";
      readonly jsxAttribute: ts.JsxAttribute;
      readonly propName: string;
      readonly propDeclaration?: ts.Declaration;
      readonly componentDeclaration?: ts.Declaration;
    };

export type ExactBoundaryCandidateMetadata =
  | {
      readonly kind: "call_parameter";
      readonly callExpression: ts.CallExpression;
      readonly argumentIndex: number;
      readonly parameterName?: string;
      readonly parameterDeclaration: ts.ParameterDeclaration;
      readonly calleeDeclaration?: ts.Declaration;
    }
  | {
      readonly kind: "object_property";
      readonly objectProperty: ts.PropertyAssignment | ts.ShorthandPropertyAssignment;
      readonly propertyName: string;
      readonly propertyDeclaration: ts.Declaration;
      readonly containingCallExpression?: ts.CallExpression;
      readonly argumentIndex?: number;
      readonly parameterDeclaration?: ts.Declaration;
      readonly calleeDeclaration?: ts.Declaration;
    }
  | {
      readonly kind: "jsx_prop";
      readonly jsxAttribute: ts.JsxAttribute;
      readonly propName: string;
      readonly propDeclaration: ts.Declaration;
      readonly componentDeclaration: ts.Declaration;
    };

export type TrustedTargetOrigin = "direct" | "non_generic_alias";

export interface TrustedCandidateEvidencePart {
  readonly origin: TrustedTargetOrigin;
  readonly typeNode: ts.TypeNode;
  readonly declaration: ts.Declaration;
}

export interface TrustedCandidateEvidence {
  readonly owner: TrustedCandidateEvidencePart;
  readonly leaf: TrustedCandidateEvidencePart;
}

export type TargetOrigin =
  | {
      readonly kind: "trusted";
      readonly origin: TrustedTargetOrigin;
      readonly candidateEvidence?: TrustedCandidateEvidence;
    }
  | {
      readonly kind: "rejected";
      readonly reason: TargetRejectionReason;
    };

export interface DestinationEvidenceBase {
  readonly expression: ts.Expression;
  readonly source: ContextualTargetSource;
  readonly targetType: ts.Type;
}

export type CallParameterSlotEvidence =
  | {
      readonly kind: "exact_parameter_slot";
      readonly parameterDeclaration: ts.ParameterDeclaration;
      readonly parameterName?: string;
      readonly parameterTypeNode?: ts.TypeNode;
    }
  | {
      readonly kind: "unavailable_parameter_slot";
      readonly reason: "ambiguous_overload" | "rest_parameter" | "unresolved";
      readonly parameterDeclaration?: ts.ParameterDeclaration;
      readonly parameterTypeNode?: ts.TypeNode;
    }
  | { readonly kind: "no_parameter_slot"; readonly reason: "arity_mismatch" | "unsupported_context" };

export interface FunctionParameterEvidence extends DestinationEvidenceBase {
  readonly source: "call_argument";
  readonly callExpression: ts.CallExpression;
  readonly argumentIndex: number;
  readonly parameterSlot: CallParameterSlotEvidence;
  readonly calleeDeclaration?: ts.Declaration;
}

export interface SpreadToRestEvidence extends DestinationEvidenceBase {
  readonly source: "spread_to_rest_argument";
  readonly callExpression: ts.CallExpression;
  readonly argumentIndex: number;
  readonly parameterSlot: CallParameterSlotEvidence;
  readonly restParameterDeclaration?: ts.ParameterDeclaration;
  readonly calleeDeclaration?: ts.Declaration;
}

export interface FunctionReturnEvidence extends DestinationEvidenceBase {
  readonly source: "return_statement" | "arrow_expression_body";
  readonly functionLike: ts.SignatureDeclaration;
  readonly ownerTypeNode?: ts.TypeNode;
  readonly ownerDeclaration?: ts.Declaration;
  readonly leafTypeNode?: ts.TypeNode;
  readonly leafDeclaration?: ts.Declaration;
}

export interface CallbackReturnEvidence extends DestinationEvidenceBase {
  readonly source: "callback_return";
  readonly callbackFunction: ts.ArrowFunction | ts.FunctionExpression;
  readonly callExpression: ts.CallExpression;
  readonly argumentIndex: number;
  readonly ownerTypeNode?: ts.TypeNode;
  readonly ownerDeclaration?: ts.Declaration;
  readonly leafTypeNode?: ts.TypeNode;
  readonly leafDeclaration?: ts.Declaration;
}

export interface VariableInitializerEvidence extends DestinationEvidenceBase {
  readonly source: "variable_initializer";
  readonly variableDeclaration: ts.VariableDeclaration;
  readonly ownerTypeNode?: ts.TypeNode;
  readonly ownerDeclaration?: ts.Declaration;
  readonly leafTypeNode?: ts.TypeNode;
  readonly leafDeclaration?: ts.Declaration;
}

export interface AssignmentEvidence extends DestinationEvidenceBase {
  readonly source: "assignment_rhs";
  readonly assignment: ts.BinaryExpression;
  readonly ownerTypeNode?: ts.TypeNode;
  readonly ownerDeclaration?: ts.Declaration;
  readonly leafTypeNode?: ts.TypeNode;
  readonly leafDeclaration?: ts.Declaration;
}

export type ObjectPropertySlotEvidence =
  | {
      readonly kind: "exact_object_property_slot";
      readonly propertyDeclaration: ts.Declaration;
      readonly propertyTypeNode?: ts.TypeNode;
    }
  | { readonly kind: "unavailable_object_property_slot"; readonly reason: "nested_path" | "unresolved" }
  | {
      readonly kind: "no_object_property_slot";
      readonly reason: "dynamic_key" | "interprocedural_flow" | "unsupported_context";
    };

export interface ObjectPropertyHandoffEvidence {
  readonly typeNode?: ts.TypeNode;
  readonly declaration?: ts.Declaration;
}

export interface ObjectPropertyEvidence extends DestinationEvidenceBase {
  readonly source: "object_property";
  readonly objectProperty: ts.PropertyAssignment | ts.ShorthandPropertyAssignment;
  readonly propertyName?: string;
  readonly propertySlot: ObjectPropertySlotEvidence;
  readonly ownerEvidence?: ObjectPropertyHandoffEvidence;
  readonly leafEvidence?: ObjectPropertyHandoffEvidence;
  readonly containingCallExpression?: ts.CallExpression;
  readonly argumentIndex?: number;
  readonly parameterDeclaration?: ts.Declaration;
  readonly calleeDeclaration?: ts.Declaration;
}

export type JsxPropSlotEvidence =
  | {
      readonly kind: "exact_jsx_prop_slot";
      readonly propDeclaration: ts.Declaration;
      readonly componentDeclaration: ts.Declaration;
      readonly propTypeNode?: ts.TypeNode;
    }
  | { readonly kind: "no_jsx_prop_slot"; readonly reason: "namespace_or_member_jsx" | "unresolved" };

export interface JsxPropEvidence extends DestinationEvidenceBase {
  readonly source: "jsx_prop";
  readonly jsxAttribute: ts.JsxAttribute;
  readonly propName: string;
  readonly tagName: ts.JsxTagNameExpression;
  readonly propSlot: JsxPropSlotEvidence;
}

export type DestinationEvidence =
  | FunctionParameterEvidence
  | SpreadToRestEvidence
  | FunctionReturnEvidence
  | CallbackReturnEvidence
  | VariableInitializerEvidence
  | AssignmentEvidence
  | ObjectPropertyEvidence
  | JsxPropEvidence;

export type BoundaryMetadataResult =
  | { readonly kind: "exact"; readonly metadata: ExactBoundaryCandidateMetadata }
  | { readonly kind: "unavailable"; readonly reason: BoundaryMetadataUnavailableReason };

export type BoundaryMetadataSummary =
  | { readonly kind: "exact"; readonly boundaryKind: ExactBoundaryCandidateMetadata["kind"] }
  | { readonly kind: "unavailable"; readonly reason: BoundaryMetadataUnavailableReason };

export interface ExpressionWideningCandidate {
  readonly expression: ts.Expression;
  readonly label: string;
  readonly target: ContextualTarget;
  readonly origin: TrustedTargetOrigin;
  readonly boundary?: BoundaryCandidateMetadata;
  readonly boundaryMetadata?: BoundaryMetadataResult;
  readonly evidence?: TrustedCandidateEvidence;
}

export interface CandidateSummary {
  readonly expressionText: string;
  readonly source: ContextualTargetSource;
  readonly origin: TrustedTargetOrigin;
  readonly boundaryKind?: BoundaryCandidateMetadata["kind"];
  readonly boundaryMetadata?: BoundaryMetadataSummary;
  readonly ownerEvidence?: TrustedTargetOrigin;
  readonly leafEvidence?: TrustedTargetOrigin;
}

export interface RejectedTargetSummary {
  readonly expressionText: string;
  readonly source: ContextualTargetSource;
  readonly reason: Extract<TargetOrigin, { readonly kind: "rejected" }>["reason"];
}

export interface ExpressionWideningScanContext {
  readonly checker: ts.TypeChecker;
  readonly program: ts.Program;
}

export const summarizeBoundaryMetadata = (result: BoundaryMetadataResult): BoundaryMetadataSummary =>
  result.kind === "exact"
    ? { kind: "exact", boundaryKind: result.metadata.kind }
    : { kind: "unavailable", reason: result.reason };

export const summarizeCandidate = (candidate: ExpressionWideningCandidate): CandidateSummary => {
  const summary: CandidateSummary = {
    expressionText: candidate.expression.getText(),
    source: candidate.target.source,
    origin: candidate.origin,
  };
  if (candidate.boundary) {
    return {
      ...summary,
      boundaryKind: candidate.boundary.kind,
      ...(candidate.boundaryMetadata
        ? { boundaryMetadata: summarizeBoundaryMetadata(candidate.boundaryMetadata) }
        : {}),
      ...(candidate.evidence?.owner ? { ownerEvidence: candidate.evidence.owner.origin } : {}),
      ...(candidate.evidence?.leaf ? { leafEvidence: candidate.evidence.leaf.origin } : {}),
    };
  }
  return {
    ...summary,
    ...(candidate.boundaryMetadata ? { boundaryMetadata: summarizeBoundaryMetadata(candidate.boundaryMetadata) } : {}),
    ...(candidate.evidence?.owner ? { ownerEvidence: candidate.evidence.owner.origin } : {}),
    ...(candidate.evidence?.leaf ? { leafEvidence: candidate.evidence.leaf.origin } : {}),
  };
};

export const summarizeRejectedTarget = (
  evidence: DestinationEvidence,
  targetOrigin: TargetOrigin,
): RejectedTargetSummary | undefined =>
  targetOrigin.kind === "rejected"
    ? {
        expressionText: evidence.expression.getText(),
        source: evidence.source,
        reason: targetOrigin.reason,
      }
    : undefined;

export type { BoundaryRegistry, BoundaryRegistryMatch, ResolvedBoundarySelector } from "./widening-boundary";
export { boundaryRegistryMatchForCandidate, matchExactBoundaryMetadata } from "./widening-boundary";
export { classifyTargetOrigin, trustedOriginForEvidence } from "./widening-classifier";
export { destinationEvidenceForExpression } from "./widening-extractor";
export type {
  ContractSourceFact,
  ContractSourceRegistry,
  PrimitiveTargetFact,
  WideningFactsContext,
  WideningFactsResult,
} from "./widening-facts";
export {
  contractSourceRegistryForProgram,
  wideningFactsForCandidate,
  wideningFactsForExpressionAnalysis,
} from "./widening-facts";
export { boundaryMetadataForTrustedEvidence } from "./widening-metadata";

export type ExpressionWideningAnalysisResult =
  | { readonly kind: "candidate"; readonly candidate: ExpressionWideningCandidate }
  | {
      readonly kind: "rejected";
      readonly evidence: DestinationEvidence;
      readonly targetOrigin: Extract<TargetOrigin, { readonly kind: "rejected" }>;
    }
  | { readonly kind: "none" };

export type ExpressionWideningDebugSummary =
  | { readonly kind: "candidate"; readonly summary: CandidateSummary }
  | { readonly kind: "rejected"; readonly summary: RejectedTargetSummary }
  | { readonly kind: "none" };

export { expressionWideningAnalysisForExpression } from "./widening-candidate";

import { expressionWideningAnalysisForExpression } from "./widening-candidate";

export const contextualTargetForExpression = (
  expression: ts.Expression,
  context: ExpressionWideningScanContext,
): ExpressionWideningCandidate | undefined => {
  const analysis = expressionWideningAnalysisForExpression(expression, context);
  return analysis.kind === "candidate" ? analysis.candidate : undefined;
};

export const summarizeExpressionWideningAnalysisResult = (
  result: ExpressionWideningAnalysisResult,
): ExpressionWideningDebugSummary => {
  if (result.kind === "candidate") return { kind: "candidate", summary: summarizeCandidate(result.candidate) };
  if (result.kind === "rejected") {
    const summary = summarizeRejectedTarget(result.evidence, result.targetOrigin);
    if (!summary) return { kind: "none" };
    return { kind: "rejected", summary };
  }
  return { kind: "none" };
};

export const debugExpressionWideningSummaryForExpression = (
  expression: ts.Expression,
  context: ExpressionWideningScanContext,
): ExpressionWideningDebugSummary =>
  summarizeExpressionWideningAnalysisResult(expressionWideningAnalysisForExpression(expression, context));

export const scanExpressionWideningCandidates = (
  sourceFile: ts.SourceFile,
  context: ExpressionWideningScanContext,
): ExpressionWideningCandidate[] => {
  const candidates: ExpressionWideningCandidate[] = [];

  const visit = (node: ts.Node): void => {
    if (ts.isExpression(node)) {
      const analysis = expressionWideningAnalysisForExpression(node, context);
      if (analysis.kind === "candidate") candidates.push(analysis.candidate);
    }
    ts.forEachChild(node, visit);
  };

  visit(sourceFile);
  return candidates;
};
