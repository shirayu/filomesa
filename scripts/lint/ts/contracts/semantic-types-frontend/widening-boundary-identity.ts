import type { RuntimeBoundarySelector } from "./widening-boundary-config";

export type BoundarySelectorIdentityParts =
  | readonly ["function_parameter", string, string, string]
  | readonly ["object_property", string, string, string]
  | readonly ["jsx_prop", string, string, string];

const assertNever = (value: never): never => {
  throw new Error(`Unsupported boundary selector: ${JSON.stringify(value)}`);
};

export const boundarySelectorIdentityParts = (selector: RuntimeBoundarySelector): BoundarySelectorIdentityParts => {
  switch (selector.kind) {
    case "function_parameter":
      return [selector.kind, selector.source_file, selector.declaration_name, selector.parameter_name];
    case "object_property":
      return [selector.kind, selector.source_file, selector.owner_type_name, selector.property_name];
    case "jsx_prop":
      return [selector.kind, selector.source_file, selector.component_name, selector.prop_name];
    default:
      return assertNever(selector);
  }
};

export const boundarySelectorIdentityKey = (selector: RuntimeBoundarySelector): string =>
  JSON.stringify(boundarySelectorIdentityParts(selector));

export const formatBoundarySelectorIdentity = (selector: RuntimeBoundarySelector): string =>
  JSON.stringify(boundarySelectorIdentityParts(selector));
