import ts from "@typescript/typescript6";
import { expect } from "vitest";
import type { CandidateFieldKey } from "../closed-contract-widening/inventory-schema";
import type { DestinationEvidence, ExpressionWideningCandidate } from "./widening";
import {
  assertObjectCandidateEvidenceField,
  type ObjectCandidateEvidenceExpectation,
} from "./widening-candidate-oracles.test-support";
import type { ExtractorRowOracle } from "./widening-extractor-oracles.test-support";
import { expressionByText } from "./widening-harness";

export interface CandidateAssertionContext {
  readonly candidate: ExpressionWideningCandidate;
  readonly evidence: DestinationEvidence;
  readonly objectEvidenceExpectation?: ObjectCandidateEvidenceExpectation;
}

export const expressionByOracle = (sourceFile: ts.SourceFile, oracle: ExtractorRowOracle): ts.Expression => {
  if (oracle.selectedExpressionOccurrence === undefined) return expressionByText(sourceFile, oracle.selectedExpression);
  const matches: ts.Expression[] = [];
  const visit = (node: ts.Node): void => {
    const isDeclarationName =
      ts.isIdentifier(node) &&
      (ts.isVariableDeclaration(node.parent) || ts.isFunctionDeclaration(node.parent) || ts.isParameter(node.parent)) &&
      node.parent.name === node;
    if (ts.isExpression(node) && !isDeclarationName && node.getText() === oracle.selectedExpression) matches.push(node);
    ts.forEachChild(node, visit);
  };
  visit(sourceFile);
  const match = matches[oracle.selectedExpressionOccurrence];
  if (!match) throw new Error(`missing expression ${oracle.selectedExpression}`);
  return match;
};

const targetTypeNodeFromEvidence = (evidence: DestinationEvidence): ts.TypeNode | undefined => {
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
  return evidence.leafTypeNode;
};

const targetDeclarationFromEvidence = (evidence: DestinationEvidence): ts.Declaration | undefined => {
  if (evidence.source === "call_argument" || evidence.source === "spread_to_rest_argument") {
    return evidence.parameterSlot.kind === "exact_parameter_slot" ||
      evidence.parameterSlot.kind === "unavailable_parameter_slot"
      ? evidence.parameterSlot.parameterDeclaration
      : undefined;
  }
  if (evidence.source === "object_property") return evidence.leafEvidence?.declaration;
  if (evidence.source === "jsx_prop") {
    return evidence.propSlot.kind === "exact_jsx_prop_slot" ? evidence.propSlot.propDeclaration : undefined;
  }
  return evidence.leafDeclaration;
};

export const CANDIDATE_FIELD_ASSERTIONS = {
  expression: ({ candidate, evidence }) => expect(candidate.expression).toBe(evidence.expression),
  label: ({ candidate, evidence }) => expect(candidate.label).toBe(evidence.expression.getText()),
  "target.source": ({ candidate, evidence }) => expect(candidate.target.source).toBe(evidence.source),
  "target.type": ({ candidate, evidence }) => expect(candidate.target.type).toBe(evidence.targetType),
  "target.typeNode": ({ candidate, evidence }) => {
    expect(candidate.target.typeNode).toBeDefined();
    expect(candidate.target.typeNode).toBe(targetTypeNodeFromEvidence(evidence));
  },
  "target.declaration": ({ candidate, evidence }) => {
    expect(candidate.target.declaration).toBeDefined();
    expect(candidate.target.declaration).toBe(targetDeclarationFromEvidence(evidence));
  },
  // regex: justified - parses repository source for repository analysis or contract tooling
  origin: ({ candidate }) => expect(candidate.origin).toMatch(/^(direct|non_generic_alias)$/),
  "evidence.owner": ({ candidate, evidence, objectEvidenceExpectation }) =>
    assertObjectCandidateEvidenceField("owner", candidate.evidence, evidence, objectEvidenceExpectation),
  "evidence.leaf": ({ candidate, evidence, objectEvidenceExpectation }) =>
    assertObjectCandidateEvidenceField("leaf", candidate.evidence, evidence, objectEvidenceExpectation),
  "boundaryMetadata.exact": ({ candidate }) => expect(candidate.boundaryMetadata?.kind).toBe("exact"),
  "boundaryMetadata.unavailable": ({ candidate }) => expect(candidate.boundaryMetadata?.kind).toBe("unavailable"),
  "boundaryMetadata.metadata.parameterDeclaration": ({ candidate, evidence }) => {
    expect(candidate.boundaryMetadata?.kind).toBe("exact");
    if (candidate.boundaryMetadata?.kind !== "exact") return;
    expect(candidate.boundaryMetadata.metadata.kind).toBe("call_parameter");
    if (candidate.boundaryMetadata.metadata.kind !== "call_parameter" || evidence.source !== "call_argument") return;
    expect(evidence.parameterSlot.kind).toBe("exact_parameter_slot");
    if (evidence.parameterSlot.kind !== "exact_parameter_slot") return;
    expect(candidate.boundaryMetadata.metadata.parameterDeclaration).toBe(evidence.parameterSlot.parameterDeclaration);
  },
  "boundaryMetadata.metadata.propertyDeclaration": ({ candidate, evidence }) => {
    expect(candidate.boundaryMetadata?.kind).toBe("exact");
    if (candidate.boundaryMetadata?.kind !== "exact") return;
    expect(candidate.boundaryMetadata.metadata.kind).toBe("object_property");
    if (candidate.boundaryMetadata.metadata.kind !== "object_property" || evidence.source !== "object_property") return;
    expect(evidence.propertySlot.kind).toBe("exact_object_property_slot");
    if (evidence.propertySlot.kind !== "exact_object_property_slot") return;
    expect(candidate.boundaryMetadata.metadata.propertyDeclaration).toBe(evidence.propertySlot.propertyDeclaration);
  },
  "boundaryMetadata.metadata.propDeclaration": ({ candidate, evidence }) => {
    expect(candidate.boundaryMetadata?.kind).toBe("exact");
    if (candidate.boundaryMetadata?.kind !== "exact") return;
    expect(candidate.boundaryMetadata.metadata.kind).toBe("jsx_prop");
    if (candidate.boundaryMetadata.metadata.kind !== "jsx_prop" || evidence.source !== "jsx_prop") return;
    expect(evidence.propSlot.kind).toBe("exact_jsx_prop_slot");
    if (evidence.propSlot.kind !== "exact_jsx_prop_slot") return;
    expect(candidate.boundaryMetadata.metadata.propDeclaration).toBe(evidence.propSlot.propDeclaration);
  },
  "boundaryMetadata.metadata.componentDeclaration": ({ candidate, evidence }) => {
    expect(candidate.boundaryMetadata?.kind).toBe("exact");
    if (candidate.boundaryMetadata?.kind !== "exact") return;
    expect(candidate.boundaryMetadata.metadata.kind).toBe("jsx_prop");
    if (candidate.boundaryMetadata.metadata.kind !== "jsx_prop" || evidence.source !== "jsx_prop") return;
    expect(evidence.propSlot.kind).toBe("exact_jsx_prop_slot");
    if (evidence.propSlot.kind !== "exact_jsx_prop_slot") return;
    expect(candidate.boundaryMetadata.metadata.componentDeclaration).toBe(evidence.propSlot.componentDeclaration);
  },
} satisfies Record<CandidateFieldKey, (context: CandidateAssertionContext) => void>;

export const assertCompleteCandidate = (
  candidate: ExpressionWideningCandidate,
  evidence: DestinationEvidence,
  requiredFields: readonly CandidateFieldKey[],
  objectEvidenceExpectation?: ObjectCandidateEvidenceExpectation,
): void => {
  for (const field of requiredFields) {
    CANDIDATE_FIELD_ASSERTIONS[field]({ candidate, evidence, objectEvidenceExpectation });
  }
};
