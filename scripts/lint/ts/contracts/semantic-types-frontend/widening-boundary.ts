import type ts from "@typescript/typescript6";
import type { ExactBoundaryCandidateMetadata, ExpressionWideningCandidate } from "./widening";

export type ResolvedBoundarySelector =
  | {
      readonly kind: "function_parameter";
      readonly parameterDeclaration: ts.ParameterDeclaration;
    }
  | {
      readonly kind: "object_property";
      readonly propertyDeclaration: ts.Declaration;
    }
  | {
      readonly kind: "jsx_prop";
      readonly propDeclaration: ts.Declaration;
      readonly componentDeclaration: ts.Declaration;
    };

export interface BoundaryRegistry {
  readonly selectors: readonly ResolvedBoundarySelector[];
}

export type BoundaryRegistryMatch =
  | {
      readonly kind: "registered_boundary";
      readonly selector: ResolvedBoundarySelector;
    }
  | {
      readonly kind: "not_registered_boundary";
      readonly reason: "missing_exact_metadata" | "metadata_unavailable" | "selector_not_registered";
    };

const selectorForExactMetadata = (
  metadata: ExactBoundaryCandidateMetadata,
  registry: BoundaryRegistry,
): ResolvedBoundarySelector | undefined =>
  registry.selectors.find((selector) => {
    if (metadata.kind === "call_parameter") {
      return selector.kind === "function_parameter" && selector.parameterDeclaration === metadata.parameterDeclaration;
    }
    if (metadata.kind === "object_property") {
      return selector.kind === "object_property" && selector.propertyDeclaration === metadata.propertyDeclaration;
    }
    return (
      selector.kind === "jsx_prop" &&
      selector.propDeclaration === metadata.propDeclaration &&
      selector.componentDeclaration === metadata.componentDeclaration
    );
  });

export const matchExactBoundaryMetadata = (
  metadata: ExactBoundaryCandidateMetadata,
  registry: BoundaryRegistry,
): BoundaryRegistryMatch => {
  const selector = selectorForExactMetadata(metadata, registry);
  return selector
    ? { kind: "registered_boundary", selector }
    : { kind: "not_registered_boundary", reason: "selector_not_registered" };
};

export const boundaryRegistryMatchForCandidate = (
  candidate: ExpressionWideningCandidate,
  registry: BoundaryRegistry,
): BoundaryRegistryMatch => {
  const boundaryMetadata = candidate.boundaryMetadata;
  if (!boundaryMetadata) return { kind: "not_registered_boundary", reason: "missing_exact_metadata" };
  if (boundaryMetadata.kind === "unavailable") {
    return { kind: "not_registered_boundary", reason: "metadata_unavailable" };
  }
  return matchExactBoundaryMetadata(boundaryMetadata.metadata, registry);
};
