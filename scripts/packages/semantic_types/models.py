"""Validated semantic identifier policy models."""

from enum import StrEnum
from typing import Annotated, NewType

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class RuntimeRepresentation(StrEnum):
    UUID = "uuid"
    STRING = "string"
    INTEGER = "integer"


class EnforcementTarget(StrEnum):
    BACKEND = "backend"
    FRONTEND = "frontend"


class FrontendEnforcementMode(StrEnum):
    MIGRATED_ONLY = "migrated_only"
    ALWAYS = "always"


class NameMatcherKind(StrEnum):
    EXACT_MATCH = "exact_match"
    PARTIAL_MATCH = "partial_match"
    SUFFIX = "suffix"
    PREFIX = "prefix"


SemanticTypeCategory = NewType("SemanticTypeCategory", str)
SemanticIdentifierName = NewType("SemanticIdentifierName", str)
PythonTypeName = NewType("PythonTypeName", str)
TypeScriptTypeName = NewType("TypeScriptTypeName", str)
SemanticPolicyOwner = NewType("SemanticPolicyOwner", str)
SemanticPolicyParser = NewType("SemanticPolicyParser", str)
SemanticPolicyBoundary = NewType("SemanticPolicyBoundary", str)
SemanticDiagnosticCode = NewType("SemanticDiagnosticCode", str)
FrontendRelationMessage = NewType("FrontendRelationMessage", str)
ExemptionReason = NewType("ExemptionReason", str)
ForbiddenExemptionTerm = NewType("ForbiddenExemptionTerm", str)


def required_diagnostic_codes() -> set[SemanticDiagnosticCode]:
    return {
        *(SemanticDiagnosticCode(f"SEMTYP00{number}") for number in range(1, 8)),
        SemanticDiagnosticCode("SEMTYP011"),
        SemanticDiagnosticCode("SEMTYP012"),
    }


SemanticTypeCategoryField = Annotated[
    SemanticTypeCategory,
    Field(min_length=1, pattern=r"^[a-z][a-z0-9_]*$"),
]
SemanticIdentifierNameField = Annotated[SemanticIdentifierName, Field(min_length=1)]
PythonTypeNameField = Annotated[PythonTypeName, Field(min_length=1, pattern=r"^[A-Z][A-Za-z0-9]*$")]
TypeScriptTypeNameField = Annotated[TypeScriptTypeName, Field(min_length=1, pattern=r"^[A-Z][A-Za-z0-9]*$")]
SemanticPolicyOwnerField = Annotated[SemanticPolicyOwner, Field(min_length=1)]
SemanticPolicyParserField = Annotated[SemanticPolicyParser, Field(min_length=1)]
SemanticPolicyBoundaryField = Annotated[SemanticPolicyBoundary, Field(min_length=1)]
SemanticDiagnosticCodeField = Annotated[SemanticDiagnosticCode, Field(pattern=r"^SEMTYP\d{3}$")]
FrontendRelationMessageField = Annotated[FrontendRelationMessage, Field(min_length=1)]
ExemptionReasonField = Annotated[ExemptionReason, Field(min_length=1)]
ForbiddenExemptionTermField = Annotated[ForbiddenExemptionTerm, Field(min_length=1)]


class SemanticExemptionCategory(StrEnum):
    TRANSPORT = "transport"
    LOCAL = "local"
    EXTERNAL = "external"
    FALSE_POSITIVE = "false_positive"


class BackendAllowedContextKind(StrEnum):
    CLASS = "class"
    FUNCTION = "function"


class BackendStructuredContextKind(StrEnum):
    FASTAPI_ROUTE_PARAMETER = "fastapi_route_parameter"


class NameMatcher(BaseModel):
    """A single name-matching rule driving candidate detection (no Python-side hardcoding)."""

    model_config = ConfigDict(extra="forbid")

    kind: NameMatcherKind
    value: str = Field(min_length=1)
    require_longer_than: int = Field(
        default=0,
        ge=0,
        description="For suffix/prefix: name must be strictly longer than this to match "
        "(excludes the bare pattern itself, e.g. a variable literally named 'Id').",
    )

    def matches(self, name: str) -> bool:
        if self.kind == NameMatcherKind.EXACT_MATCH:
            return name == self.value
        if self.kind == NameMatcherKind.PARTIAL_MATCH:
            return self.value.lower() in name.lower()
        if self.kind == NameMatcherKind.SUFFIX:
            return name.endswith(self.value) and len(name) > self.require_longer_than
        return name.startswith(self.value) and len(name) > self.require_longer_than


class IdentifierPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid")

    category: SemanticTypeCategoryField
    names: list[SemanticIdentifierNameField] = Field(min_length=1)
    matchers: Annotated[list[NameMatcher], Field(default_factory=list)]
    python_type: PythonTypeNameField
    typescript_type: TypeScriptTypeNameField
    runtime: RuntimeRepresentation
    owner: SemanticPolicyOwnerField
    parser: SemanticPolicyParserField
    boundaries: list[SemanticPolicyBoundaryField] = Field(min_length=1)
    generate_frontend_brand: bool
    decision_notes: list[str] = Field(default_factory=list)
    enforcement_scope: list[EnforcementTarget] = Field(
        default_factory=lambda: [EnforcementTarget.BACKEND, EnforcementTarget.FRONTEND],
        min_length=1,
    )
    frontend_enforcement: FrontendEnforcementMode = FrontendEnforcementMode.MIGRATED_ONLY

    @property
    def applies_to_backend(self) -> bool:
        return EnforcementTarget.BACKEND in self.enforcement_scope

    @property
    def applies_to_frontend(self) -> bool:
        return EnforcementTarget.FRONTEND in self.enforcement_scope

    def matches_name(self, name: str) -> bool:
        return name in self.names or any(matcher.matches(name) for matcher in self.matchers)

    @field_validator("names")
    @classmethod
    def _reject_camel_case(cls, names: list[SemanticIdentifierName]) -> list[SemanticIdentifierName]:
        # names records only the backend (snake_case) spelling; the frontend scanner derives
        # the camelCase form by normalizing identifiers before comparison (see
        # scripts/lint/ts/contracts/semantic-types-frontend/candidates.ts's toSnakeCase), so a literal camelCase
        # entry here would be redundant and could silently drift from its snake_case sibling.
        camel_case_names = [name for name in names if any(character.isupper() for character in name)]
        if camel_case_names:
            raise ValueError(f"names must be snake_case only, found camelCase entries: {camel_case_names}")
        return names

    @model_validator(mode="after")
    def validate_frontend_settings(self) -> IdentifierPolicy:
        if len(self.enforcement_scope) != len(set(self.enforcement_scope)):
            raise ValueError("enforcement_scope entries must be unique")
        if any(not note.strip() for note in self.decision_notes):
            raise ValueError("decision_notes entries must be non-empty")
        if self.generate_frontend_brand and not self.applies_to_frontend:
            raise ValueError("generate_frontend_brand requires frontend enforcement scope")
        if self.frontend_enforcement == FrontendEnforcementMode.ALWAYS and not self.applies_to_frontend:
            raise ValueError("frontend_enforcement=always requires frontend enforcement scope")
        return self


class ForbiddenFrontendTypeRelation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    from_type: TypeScriptTypeNameField
    to_type: TypeScriptTypeNameField
    diagnostic_code: SemanticDiagnosticCodeField
    message: FrontendRelationMessageField


class BackendAllowedContext(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: BackendAllowedContextKind
    exact: SemanticIdentifierNameField


class BackendStructuredContext(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: BackendStructuredContextKind
    names: list[SemanticIdentifierNameField] = Field(min_length=1)


class ExemptionReasonPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid")

    minimum_length: int = Field(ge=1)
    forbidden_terms: list[ForbiddenExemptionTermField]


class FrontendExemptionBudget(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_total: int = Field(ge=0)
    by_reason: dict[ExemptionReasonField, int]

    @field_validator("by_reason")
    @classmethod
    def _validate_reason_budgets(cls, budgets: dict[ExemptionReason, int]) -> dict[ExemptionReason, int]:
        if any(not reason.strip() for reason in budgets):
            raise ValueError("frontend exemption budget reasons must be non-empty")
        if any(limit < 0 for limit in budgets.values()):
            raise ValueError("frontend exemption budget values must be non-negative")
        return budgets


class SemanticTypesPolicy(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: int = Field(ge=1)
    unregistered_id_matchers: Annotated[list[NameMatcher], Field(default_factory=list)]
    excluded_name_matchers: Annotated[list[NameMatcher], Field(default_factory=list)]
    diagnostic_codes: dict[SemanticDiagnosticCodeField, str]
    identifiers: list[IdentifierPolicy]
    forbidden_frontend_casts: Annotated[list[ForbiddenFrontendTypeRelation], Field(default_factory=list)]
    forbidden_frontend_comparisons: Annotated[list[ForbiddenFrontendTypeRelation], Field(default_factory=list)]
    allowed_categories: list[SemanticExemptionCategory]
    backend_allowed_contexts: list[BackendAllowedContext]
    backend_structured_contexts: list[BackendStructuredContext]
    exemption_reasons: ExemptionReasonPolicy
    frontend_exemption_budget: FrontendExemptionBudget

    def is_candidate_name(self, name: str) -> bool:
        """A name is a candidate if it matches a registered identifier (config-driven, e.g.
        `text_content`) or an unregistered-id heuristic (to catch new `_id`-style fields
        before they are added to policy). No matching logic is hardcoded outside this policy."""
        return any(item.applies_to_backend and item.matches_name(name) for item in self.identifiers) or any(
            matcher.matches(name) for matcher in self.unregistered_id_matchers
        )

    @model_validator(mode="after")
    def validate_uniqueness(self) -> SemanticTypesPolicy:
        categories = [item.category for item in self.identifiers]
        if len(categories) != len(set(categories)):
            raise ValueError("identifier categories must be unique")
        names = [name for item in self.identifiers for name in item.names]
        if len(names) != len(set(names)):
            raise ValueError("identifier names must map to one category")
        if set(self.diagnostic_codes) != required_diagnostic_codes():
            raise ValueError("diagnostic_codes must define SEMTYP001 through SEMTYP007 plus SEMTYP011 and SEMTYP012")
        context_keys = [(item.kind, tuple(sorted(item.names))) for item in self.backend_structured_contexts]
        if len(context_keys) != len(set(context_keys)):
            raise ValueError("backend structured contexts must be unique")
        if any(len(item.names) != len(set(item.names)) for item in self.backend_structured_contexts):
            raise ValueError("backend structured context names must be unique")
        frontend_types = {
            item.typescript_type
            for item in self.identifiers
            if item.generate_frontend_brand and item.applies_to_frontend
        }
        for relation in [*self.forbidden_frontend_casts, *self.forbidden_frontend_comparisons]:
            relation_types = {relation.from_type, relation.to_type}
            unknown_types = relation_types - frontend_types
            if unknown_types:
                raise ValueError(f"frontend relation references unknown generated frontend type(s): {unknown_types}")
        normalized_terms = [term.strip().lower() for term in self.exemption_reasons.forbidden_terms]
        if any(not term for term in normalized_terms) or len(normalized_terms) != len(set(normalized_terms)):
            raise ValueError("exemption reason forbidden terms must be non-empty and unique")
        return self
