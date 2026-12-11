import {
  callContract,
  jsxContract,
  metadataUnavailable,
  metadataUnavailableContract,
  noBoundaryContract,
  objectContract,
  outOfScope,
  rejected,
  scenario,
  supported,
} from "./inventory-builders";
import type { ResolverInventoryRow } from "./inventory-schema";

export const RESOLVER_INVENTORY_ROWS = [
  supported(
    scenario("direct-variable-initializer", "direct_variable_initializer", "variable_initializer", "direct_primitive"),
    "direct",
    noBoundaryContract("variable_initializer"),
  ),
  supported(
    scenario("direct-assignment-rhs", "direct_assignment_rhs", "assignment_rhs", "direct_primitive"),
    "direct",
    noBoundaryContract("assignment_rhs"),
  ),
  supported(
    scenario("direct-return-statement", "direct_return_statement", "return_statement", "direct_primitive"),
    "direct",
    noBoundaryContract("return_statement"),
  ),
  supported(
    scenario("direct-arrow-body", "direct_arrow_body", "arrow_expression_body", "direct_primitive"),
    "direct",
    noBoundaryContract("arrow_expression_body"),
  ),
  supported(
    scenario("direct-call-argument", "direct_call_argument", "call_argument", "direct_primitive"),
    "direct",
    callContract,
  ),
  supported(
    scenario("direct-object-property", "object_property", "object_property", "direct_primitive"),
    "direct",
    objectContract,
  ),
  supported(
    scenario("direct-jsx-prop-self-closing", "jsx_prop", "jsx_self_closing_prop", "direct_primitive"),
    "direct",
    jsxContract,
  ),
  supported(
    scenario("direct-jsx-prop-opening", "jsx_prop", "jsx_opening_prop", "direct_primitive"),
    "direct",
    jsxContract,
  ),
  supported(
    scenario("direct-callback-return", "callback_return", "callback_return", "direct_primitive"),
    "direct",
    noBoundaryContract("callback_return"),
  ),
  supported(
    scenario("literal-union-call-argument", "direct_call_argument", "call_argument", "literal_union"),
    "direct",
    callContract,
  ),
  supported(
    scenario("same-file-alias-call-argument", "direct_call_argument", "call_argument", "non_generic_alias"),
    "non_generic_alias",
    callContract,
  ),
  supported(
    scenario("same-file-alias-object-property", "object_property", "object_property", "non_generic_alias"),
    "non_generic_alias",
    objectContract,
  ),
  supported(
    scenario(
      "imported-alias-variable",
      "imported_non_generic_alias_variable",
      "variable_initializer",
      "non_generic_alias",
      "imported",
    ),
    "non_generic_alias",
    noBoundaryContract("variable_initializer"),
  ),
  supported(
    scenario(
      "imported-alias-object-property",
      "imported_non_generic_alias_object_property",
      "object_property",
      "non_generic_alias",
      "imported",
      ["review_finding", "schema_contract"],
    ),
    "non_generic_alias",
    objectContract,
  ),
  supported(
    scenario(
      "imported-alias-jsx-props",
      "imported_non_generic_alias_jsx_props",
      "jsx_self_closing_prop",
      "non_generic_alias",
      "imported",
      ["review_finding", "schema_contract"],
    ),
    "non_generic_alias",
    jsxContract,
  ),
  supported(
    scenario("object-shorthand-property", "object_property", "object_shorthand_property", "direct_primitive"),
    "direct",
    objectContract,
  ),
  supported(
    scenario("resolved-overload-call", "resolved_overload", "overload", "direct_primitive"),
    "direct",
    callContract,
  ),
  supported(
    scenario("optional-parameter-call", "optional_parameter", "call_argument", "direct_primitive"),
    "direct",
    callContract,
  ),
  metadataUnavailable(
    scenario("ambiguous-overload", "metadata_unavailable_boundary", "overload", "direct_primitive"),
    "ambiguous_overload",
    metadataUnavailableContract("call_argument"),
  ),
  metadataUnavailable(
    scenario("rest-parameter", "metadata_unavailable_boundary", "rest_parameter", "direct_primitive"),
    "rest_parameter",
    metadataUnavailableContract("spread_to_rest_argument"),
  ),
  metadataUnavailable(
    scenario("nested-object-path", "metadata_unavailable_boundary", "nested_object_property", "direct_primitive"),
    "nested_path",
    metadataUnavailableContract("object_property"),
  ),
  rejected(
    scenario("unresolved-boundary", "metadata_unavailable_boundary", "call_argument", "unresolved"),
    "unsupported_rejection",
    "unresolved",
  ),
  rejected(
    scenario("generic-alias-same-file", "future_alias_graph", "call_argument", "generic_alias"),
    "future_rejection",
    "future_generic_alias_graph",
  ),
  rejected(
    scenario("generic-alias-imported", "future_alias_graph", "call_argument", "generic_alias", "imported"),
    "future_rejection",
    "future_generic_alias_graph",
  ),
  rejected(
    scenario("wrapped-generic-alias", "future_alias_graph", "call_argument", "wrapped_generic_alias"),
    "future_rejection",
    "future_wrapped_generic_alias_graph",
  ),
  rejected(
    scenario("conditional-alias", "future_alias_graph", "call_argument", "conditional"),
    "future_rejection",
    "future_conditional_alias_graph",
  ),
  rejected(
    scenario("wrapped-conditional-alias", "future_alias_graph", "call_argument", "wrapped_conditional"),
    "future_rejection",
    "future_wrapped_conditional_alias_graph",
  ),
  rejected(
    scenario("mapped-type", "future_alias_graph", "call_argument", "mapped"),
    "future_rejection",
    "future_mapped_type_graph",
  ),
  rejected(
    scenario("indexed-access-type", "future_alias_graph", "call_argument", "indexed_access"),
    "future_rejection",
    "future_indexed_access_graph",
  ),
  rejected(
    scenario("utility-type", "future_alias_graph", "call_argument", "utility"),
    "future_rejection",
    "future_utility_type_graph",
  ),
  rejected(
    scenario("component-props-type", "future_alias_graph", "jsx_self_closing_prop", "component_props"),
    "future_rejection",
    "future_component_props_graph",
  ),
  rejected(
    scenario("generic-owner-object", "future_alias_graph", "object_property", "generic_owner_object"),
    "future_rejection",
    "future_generic_owner_object_graph",
  ),
  rejected(
    scenario("conditional-owner-object", "future_alias_graph", "object_property", "conditional_owner_object"),
    "future_rejection",
    "future_conditional_owner_object_graph",
  ),
  rejected(
    scenario("direct-concrete-array", "future_alias_graph", "call_argument", "direct_concrete_array"),
    "future_rejection",
    "future_direct_concrete_container_target",
  ),
  rejected(
    scenario("direct-concrete-tuple", "future_alias_graph", "call_argument", "direct_concrete_tuple"),
    "future_rejection",
    "future_direct_concrete_container_target",
  ),
  rejected(
    scenario("inference-derived-callback", "future_alias_graph", "callback_return", "inference_derived_callback"),
    "future_rejection",
    "future_inference_derived_callback",
  ),
  rejected(
    scenario("recursive-alias-guard", "recursive_alias_guard", "call_argument", "wrapped_generic_alias", "same_file", [
      "review_finding",
      "reference_findings",
    ]),
    "future_rejection",
    "future_wrapped_generic_alias_graph",
  ),
  rejected(
    scenario("direct-type-parameter", "unsupported_target", "type_parameter", "type_parameter"),
    "unsupported_rejection",
    "generic_type_parameter",
  ),
  rejected(
    scenario("constraint-derived-type-parameter", "unsupported_target", "type_parameter", "constraint_derived"),
    "unsupported_rejection",
    "constraint_derived_target",
  ),
  rejected(
    scenario("generic-array", "unsupported_target", "call_argument", "generic_array"),
    "unsupported_rejection",
    "generic_array_target",
  ),
  rejected(
    scenario("readonly-generic-array", "unsupported_target", "call_argument", "readonly_generic_array"),
    "unsupported_rejection",
    "generic_readonly_array_target",
  ),
  rejected(
    scenario("generic-object-property", "unsupported_target", "object_property", "generic_owner_object"),
    "unsupported_rejection",
    "generic_object_property",
  ),
  rejected(
    scenario("generic-callback-return", "unsupported_target", "callback_return", "generic_callback_return"),
    "unsupported_rejection",
    "generic_callback_return",
  ),
  rejected(
    scenario("dynamic-computed-key", "unsupported_target", "dynamic_computed_key", "unsupported"),
    "unsupported_rejection",
    "dynamic_key",
  ),
  rejected(
    scenario("namespace-member-jsx", "unsupported_target", "jsx_namespace_or_member_prop", "unsupported"),
    "unsupported_rejection",
    "namespace_or_member_jsx",
  ),
  rejected(
    scenario("non-rest-arity-mismatch", "unsupported_target", "call_argument", "unsupported"),
    "unsupported_rejection",
    "unsupported_context",
  ),
  rejected(
    scenario("interprocedural-object-flow", "unsupported_target", "object_property", "unsupported"),
    "unsupported_rejection",
    "interprocedural_flow",
  ),
  rejected(
    scenario("unresolved-target", "unsupported_target", "call_argument", "unresolved"),
    "unsupported_rejection",
    "unresolved",
  ),
  outOfScope(
    scenario(
      "primitive-type-exempt-non-interference",
      "out_of_scope_policy",
      "variable_initializer",
      "direct_primitive",
      "not_applicable",
      ["schema_contract", "reference_findings"],
    ),
    "primitive_type_exempt_non_interference",
    "no_facts",
  ),
  outOfScope(
    scenario(
      "closed-contract-boundary-exempt-tag",
      "out_of_scope_policy",
      "call_argument",
      "direct_primitive",
      "not_applicable",
      ["schema_contract", "reference_findings"],
    ),
    "ccw_boundary_exempt_tag",
    "no_facts",
  ),
] as const satisfies readonly ResolverInventoryRow[];
