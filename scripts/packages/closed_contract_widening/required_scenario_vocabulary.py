"""Vocabulary for the closed contract widening required audit scenario oracle.

These enums intentionally are NOT generated from, or shared with, the TypeScript
actual inventory's vocabulary (`ResolverScenarioKind`, `ResolverSyntaxKind`, ... in
`closed-contract-widening/inventory-schema.ts`). The required audit scenario list is
an independent oracle transcribed from the stable acceptance contract and review
findings, so its vocabulary must not be coupled to the actual inventory's TypeScript
schema module.
"""

from __future__ import annotations

from enum import StrEnum


class RequiredScenarioCaseKind(StrEnum):
    DIRECT_VARIABLE_INITIALIZER = "direct_variable_initializer"
    DIRECT_ASSIGNMENT_RHS = "direct_assignment_rhs"
    DIRECT_RETURN_STATEMENT = "direct_return_statement"
    DIRECT_ARROW_BODY = "direct_arrow_body"
    DIRECT_CALL_ARGUMENT = "direct_call_argument"
    OBJECT_PROPERTY = "object_property"
    JSX_PROP = "jsx_prop"
    CALLBACK_RETURN = "callback_return"
    RESOLVED_OVERLOAD = "resolved_overload"
    OPTIONAL_PARAMETER = "optional_parameter"
    IMPORTED_NON_GENERIC_ALIAS_VARIABLE = "imported_non_generic_alias_variable"
    IMPORTED_NON_GENERIC_ALIAS_OBJECT_PROPERTY = "imported_non_generic_alias_object_property"
    IMPORTED_NON_GENERIC_ALIAS_JSX_PROPS = "imported_non_generic_alias_jsx_props"
    METADATA_UNAVAILABLE_BOUNDARY = "metadata_unavailable_boundary"
    FUTURE_ALIAS_GRAPH = "future_alias_graph"
    RECURSIVE_ALIAS_GUARD = "recursive_alias_guard"
    UNSUPPORTED_TARGET = "unsupported_target"
    OUT_OF_SCOPE_POLICY = "out_of_scope_policy"


class RequiredScenarioDeclarationOrigin(StrEnum):
    SAME_FILE = "same_file"
    IMPORTED = "imported"
    NOT_APPLICABLE = "not_applicable"


class RequiredScenarioSource(StrEnum):
    REQUIRED_ACCEPTANCE = "required_acceptance"
    REVIEW_FINDING = "review_finding"
    SCHEMA_CONTRACT = "schema_contract"
    REFERENCE_FINDINGS = "reference_findings"


class RequiredScenarioSyntax(StrEnum):
    VARIABLE_INITIALIZER = "variable_initializer"
    ASSIGNMENT_RHS = "assignment_rhs"
    RETURN_STATEMENT = "return_statement"
    ARROW_EXPRESSION_BODY = "arrow_expression_body"
    CALL_ARGUMENT = "call_argument"
    SPREAD_TO_REST_ARGUMENT = "spread_to_rest_argument"
    CALLBACK_RETURN = "callback_return"
    OBJECT_PROPERTY = "object_property"
    OBJECT_SHORTHAND_PROPERTY = "object_shorthand_property"
    NESTED_OBJECT_PROPERTY = "nested_object_property"
    DYNAMIC_COMPUTED_KEY = "dynamic_computed_key"
    JSX_SELF_CLOSING_PROP = "jsx_self_closing_prop"
    JSX_OPENING_PROP = "jsx_opening_prop"
    JSX_NAMESPACE_OR_MEMBER_PROP = "jsx_namespace_or_member_prop"
    TYPE_PARAMETER = "type_parameter"
    OVERLOAD = "overload"
    REST_PARAMETER = "rest_parameter"


class RequiredScenarioTargetGraph(StrEnum):
    DIRECT_PRIMITIVE = "direct_primitive"
    LITERAL_UNION = "literal_union"
    NON_GENERIC_ALIAS = "non_generic_alias"
    GENERIC_ALIAS = "generic_alias"
    WRAPPED_GENERIC_ALIAS = "wrapped_generic_alias"
    CONDITIONAL = "conditional"
    WRAPPED_CONDITIONAL = "wrapped_conditional"
    MAPPED = "mapped"
    INDEXED_ACCESS = "indexed_access"
    UTILITY = "utility"
    COMPONENT_PROPS = "component_props"
    GENERIC_OWNER_OBJECT = "generic_owner_object"
    CONDITIONAL_OWNER_OBJECT = "conditional_owner_object"
    GENERIC_ARRAY = "generic_array"
    READONLY_GENERIC_ARRAY = "readonly_generic_array"
    DIRECT_CONCRETE_ARRAY = "direct_concrete_array"
    DIRECT_CONCRETE_TUPLE = "direct_concrete_tuple"
    GENERIC_CALLBACK_RETURN = "generic_callback_return"
    INFERENCE_DERIVED_CALLBACK = "inference_derived_callback"
    TYPE_PARAMETER = "type_parameter"
    CONSTRAINT_DERIVED = "constraint_derived"
    UNRESOLVED = "unresolved"
    UNSUPPORTED = "unsupported"


class RequiredScenarioExpectationKind(StrEnum):
    SUPPORTED_CANDIDATE = "supported_candidate"
    METADATA_UNAVAILABLE = "metadata_unavailable"
    REJECTED = "rejected"
    OUT_OF_SCOPE = "out_of_scope"


class RequiredScenarioClassification(StrEnum):
    SUPPORTED_POSITIVE = "supported_positive"
    METADATA_UNAVAILABLE = "metadata_unavailable"
    FUTURE_REJECTION = "future_rejection"
    UNSUPPORTED_REJECTION = "unsupported_rejection"
    OUT_OF_WIDENING_RESOLVER_SCOPE = "out_of_widening_resolver_scope"


class RequiredScenarioContractDestination(StrEnum):
    NONE = ""
    VARIABLE_INITIALIZER = "variable_initializer"
    ASSIGNMENT_RHS = "assignment_rhs"
    RETURN_STATEMENT = "return_statement"
    ARROW_EXPRESSION_BODY = "arrow_expression_body"
    CALLBACK_RETURN = "callback_return"
    CALL_ARGUMENT = "call_argument"
    OBJECT_PROPERTY = "object_property"
    JSX_PROP = "jsx_prop"
    SPREAD_TO_REST_ARGUMENT = "spread_to_rest_argument"


class RequiredScenarioContractBoundary(StrEnum):
    NONE_VALUE = ""
    NO_BOUNDARY = "none"
    EXACT_CALL_PARAMETER = "exact_call_parameter"
    EXACT_OBJECT_PROPERTY = "exact_object_property"
    EXACT_JSX_PROP = "exact_jsx_prop"
    UNAVAILABLE = "unavailable"


class RequiredScenarioPayloadSource(StrEnum):
    NONE = ""
    TARGET_TYPE_NODE = "target_type_node"
    TARGET_DECLARATION = "target_declaration"
    OWNER_LEAF_EVIDENCE = "owner_leaf_evidence"
    TARGET_TYPE = "target_type"


class RequiredScenarioExtractorSource(StrEnum):
    """Mirrors `ContextualTargetSource` (semantic-types-frontend/widening.ts) as an
    independent vocabulary; not imported from the TS module.

    Only `rejected` scenarios set this field on `RequiredAuditScenario`. It freezes
    the non-trivial `syntax -> extractor source` mapping that
    `deriveStageExpectations()` (`sourceForSyntax()`) computes on the TS side, so a
    wrong mapping cannot go undetected merely because the actual inventory and its
    own derivation agree with each other.
    """

    NONE = ""
    VARIABLE_INITIALIZER = "variable_initializer"
    ASSIGNMENT_RHS = "assignment_rhs"
    RETURN_STATEMENT = "return_statement"
    ARROW_EXPRESSION_BODY = "arrow_expression_body"
    CALL_ARGUMENT = "call_argument"
    SPREAD_TO_REST_ARGUMENT = "spread_to_rest_argument"
    OBJECT_PROPERTY = "object_property"
    JSX_PROP = "jsx_prop"
    CALLBACK_RETURN = "callback_return"


class RequiredScenarioDecisionReason(StrEnum):
    """Mirrors the `no_issue_expected` reason union of `DecisionExpectation`
    (closed-contract-widening/inventory-schema.ts) as an independent vocabulary.

    Only `out_of_scope` scenarios set this field on `RequiredAuditScenario`. It
    freezes the non-trivial `out-of-scope reason -> decision reason` mapping that
    `deriveStageExpectations()` (`decisionReasonForOutOfScope()`) computes on the TS
    side.
    """

    NONE = ""
    FUTURE_OR_UNSUPPORTED = "future_or_unsupported"
    NO_FACTS = "no_facts"
    ALREADY_CONTAINS_SOURCE = "already_contains_source"
    REGISTERED_BOUNDARY = "registered_boundary"
    EXEMPTION = "exemption"
    METADATA_UNAVAILABLE = "metadata_unavailable"
    OUT_OF_SCOPE = "out_of_scope"


class RequiredScenarioCandidateFieldKey(StrEnum):
    """Mirrors `CandidateFieldKey` (closed-contract-widening/inventory-schema.ts) as an
    independent vocabulary; not imported from the TS module."""

    EXPRESSION = "expression"
    LABEL = "label"
    TARGET_SOURCE = "target.source"
    TARGET_TYPE = "target.type"
    TARGET_TYPE_NODE = "target.typeNode"
    TARGET_DECLARATION = "target.declaration"
    ORIGIN = "origin"
    EVIDENCE_OWNER = "evidence.owner"
    EVIDENCE_LEAF = "evidence.leaf"
    BOUNDARY_METADATA_EXACT = "boundaryMetadata.exact"
    BOUNDARY_METADATA_UNAVAILABLE = "boundaryMetadata.unavailable"
    BOUNDARY_METADATA_PARAMETER_DECLARATION = "boundaryMetadata.metadata.parameterDeclaration"
    BOUNDARY_METADATA_PROPERTY_DECLARATION = "boundaryMetadata.metadata.propertyDeclaration"
    BOUNDARY_METADATA_PROP_DECLARATION = "boundaryMetadata.metadata.propDeclaration"
    BOUNDARY_METADATA_COMPONENT_DECLARATION = "boundaryMetadata.metadata.componentDeclaration"


_COMMON_FIELDS = (
    RequiredScenarioCandidateFieldKey.EXPRESSION,
    RequiredScenarioCandidateFieldKey.LABEL,
    RequiredScenarioCandidateFieldKey.TARGET_SOURCE,
    RequiredScenarioCandidateFieldKey.TARGET_TYPE,
    RequiredScenarioCandidateFieldKey.ORIGIN,
)
_TYPE_NODE_FIELDS = (*_COMMON_FIELDS, RequiredScenarioCandidateFieldKey.TARGET_TYPE_NODE)
CALL_CANDIDATE_FIELDS = (
    *_TYPE_NODE_FIELDS,
    RequiredScenarioCandidateFieldKey.TARGET_DECLARATION,
    RequiredScenarioCandidateFieldKey.BOUNDARY_METADATA_EXACT,
    RequiredScenarioCandidateFieldKey.BOUNDARY_METADATA_PARAMETER_DECLARATION,
)
OBJECT_CANDIDATE_FIELDS = (
    *_TYPE_NODE_FIELDS,
    RequiredScenarioCandidateFieldKey.EVIDENCE_OWNER,
    RequiredScenarioCandidateFieldKey.EVIDENCE_LEAF,
    RequiredScenarioCandidateFieldKey.BOUNDARY_METADATA_EXACT,
    RequiredScenarioCandidateFieldKey.BOUNDARY_METADATA_PROPERTY_DECLARATION,
)
JSX_CANDIDATE_FIELDS = (
    *_TYPE_NODE_FIELDS,
    RequiredScenarioCandidateFieldKey.TARGET_DECLARATION,
    RequiredScenarioCandidateFieldKey.BOUNDARY_METADATA_EXACT,
    RequiredScenarioCandidateFieldKey.BOUNDARY_METADATA_PROP_DECLARATION,
    RequiredScenarioCandidateFieldKey.BOUNDARY_METADATA_COMPONENT_DECLARATION,
)
NO_BOUNDARY_CANDIDATE_FIELDS = _TYPE_NODE_FIELDS
UNAVAILABLE_CANDIDATE_FIELDS = (*_COMMON_FIELDS, RequiredScenarioCandidateFieldKey.BOUNDARY_METADATA_UNAVAILABLE)


class RequiredScenarioReasonOrOrigin(StrEnum):
    NONE = ""
    DIRECT = "direct"
    NON_GENERIC_ALIAS = "non_generic_alias"
    AMBIGUOUS_OVERLOAD = "ambiguous_overload"
    REST_PARAMETER = "rest_parameter"
    NESTED_PATH = "nested_path"
    UNRESOLVED = "unresolved"
    NOT_BOUNDARY_CONTEXT = "not_boundary_context"
    FUTURE_GENERIC_ALIAS_GRAPH = "future_generic_alias_graph"
    FUTURE_WRAPPED_GENERIC_ALIAS_GRAPH = "future_wrapped_generic_alias_graph"
    FUTURE_CONDITIONAL_ALIAS_GRAPH = "future_conditional_alias_graph"
    FUTURE_WRAPPED_CONDITIONAL_ALIAS_GRAPH = "future_wrapped_conditional_alias_graph"
    FUTURE_MAPPED_TYPE_GRAPH = "future_mapped_type_graph"
    FUTURE_INDEXED_ACCESS_GRAPH = "future_indexed_access_graph"
    FUTURE_UTILITY_TYPE_GRAPH = "future_utility_type_graph"
    FUTURE_COMPONENT_PROPS_GRAPH = "future_component_props_graph"
    FUTURE_GENERIC_OWNER_OBJECT_GRAPH = "future_generic_owner_object_graph"
    FUTURE_CONDITIONAL_OWNER_OBJECT_GRAPH = "future_conditional_owner_object_graph"
    FUTURE_DIRECT_CONCRETE_CONTAINER_TARGET = "future_direct_concrete_container_target"
    FUTURE_INFERENCE_DERIVED_CALLBACK = "future_inference_derived_callback"
    GENERIC_TYPE_PARAMETER = "generic_type_parameter"
    CONSTRAINT_DERIVED_TARGET = "constraint_derived_target"
    GENERIC_ARRAY_TARGET = "generic_array_target"
    GENERIC_READONLY_ARRAY_TARGET = "generic_readonly_array_target"
    GENERIC_OBJECT_PROPERTY = "generic_object_property"
    GENERIC_CALLBACK_RETURN = "generic_callback_return"
    DYNAMIC_KEY = "dynamic_key"
    NAMESPACE_OR_MEMBER_JSX = "namespace_or_member_jsx"
    UNSUPPORTED_CONTEXT = "unsupported_context"
    INTERPROCEDURAL_FLOW = "interprocedural_flow"
    PRIMITIVE_TYPE_EXEMPT_NON_INTERFERENCE = "primitive_type_exempt_non_interference"
    CCW_BOUNDARY_EXEMPT_TAG = "ccw_boundary_exempt_tag"
