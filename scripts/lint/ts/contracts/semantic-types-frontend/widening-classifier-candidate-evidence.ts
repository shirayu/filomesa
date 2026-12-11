import ts from "@typescript/typescript6";
import type {
  DestinationEvidence,
  TrustedCandidateEvidence,
  TrustedCandidateEvidencePart,
  TrustedTargetOrigin,
} from "./widening";
import { symbolDeclarationForTypeReference } from "./widening-classifier-symbols";

const trustedObjectOwnerOrigin = (node: ts.TypeNode, checker: ts.TypeChecker): TrustedTargetOrigin | undefined => {
  if (ts.isParenthesizedTypeNode(node)) return trustedObjectOwnerOrigin(node.type, checker);
  if (ts.isTypeLiteralNode(node)) return "direct";
  if (!ts.isTypeReferenceNode(node)) return undefined;
  const declaration = symbolDeclarationForTypeReference(node, checker);
  return declaration && ts.isInterfaceDeclaration(declaration) ? "direct" : undefined;
};

const trustedCandidateEvidencePart = (
  origin: TrustedTargetOrigin | undefined,
  handoff: { readonly typeNode?: ts.TypeNode; readonly declaration?: ts.Declaration } | undefined,
): TrustedCandidateEvidencePart | undefined =>
  origin && handoff?.typeNode && handoff.declaration
    ? { origin, typeNode: handoff.typeNode, declaration: handoff.declaration }
    : undefined;

export const trustedCandidateEvidenceForObject = (
  evidence: DestinationEvidence,
  targetOrigin: TrustedTargetOrigin,
  checker: ts.TypeChecker,
): TrustedCandidateEvidence | undefined => {
  if (evidence.source !== "object_property") return undefined;
  const ownerTypeNode = evidence.ownerEvidence?.typeNode;
  const owner = ownerTypeNode
    ? trustedCandidateEvidencePart(trustedObjectOwnerOrigin(ownerTypeNode, checker), evidence.ownerEvidence)
    : undefined;
  const leaf = trustedCandidateEvidencePart(targetOrigin, evidence.leafEvidence);
  return owner && leaf ? { owner, leaf } : undefined;
};
