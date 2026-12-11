"""Policy loading, contract validation, and artifact generation."""

import hashlib
import json
import types
import uuid
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Any, TypeAliasType, Union, get_args, get_origin

from pydantic import TypeAdapter

from filomesa.domain.value_objects import identifiers, runtime_cutover_identifiers
from scripts.packages.semantic_types.models import (
    RuntimeRepresentation,
    SemanticTypesPolicy,
    required_diagnostic_codes,
)

POLICY_PATH = Path("config/policy/semantic-types.json")
ARTIFACT_PATH = Path("config/schema/semantic-types.gen.json")
POLICY_CONTRACT_ARTIFACT_PATH = Path("config/schema/semantic-types-policy.gen.json")
POLICY_CONTRACT_DIGEST_PATH = Path("config/schema/semantic-types-policy.gen.sha256")
FRONTEND_BRANDS_PATH = Path("frontend/src/types/semantic-types.gen.ts")


def _required_diagnostic_codes() -> list[str]:
    return sorted(str(code) for code in required_diagnostic_codes())


def _policy_contract_invariants() -> list[dict[str, Any]]:
    return [
        {"kind": "unique_values", "path": "identifiers", "property": "category"},
        {"kind": "unique_nested_values", "path": "identifiers", "property": "names"},
        {"kind": "exact_keys", "path": "diagnostic_codes", "values": _required_diagnostic_codes()},
        {
            "kind": "unique_composite_values",
            "path": "backend_structured_contexts",
            "properties": ["kind", "names"],
        },
        {"kind": "unique_nested_values", "path": "backend_structured_contexts", "property": "names"},
        {
            "kind": "unique_normalized_values",
            "path": "exemption_reasons.forbidden_terms",
            "normalization": "trim_lower",
        },
        {"kind": "unique_values_per_item", "path": "identifiers", "property": "enforcement_scope"},
        {"kind": "forbid_uppercase_nested_values", "path": "identifiers", "property": "names"},
        {"kind": "non_blank_nested_values", "path": "identifiers", "property": "decision_notes"},
        {"kind": "minimum_mapping_values", "path": "frontend_exemption_budget.by_reason", "minimum": 0},
        {
            "kind": "requires_contains",
            "path": "identifiers",
            "when": {"property": "generate_frontend_brand", "equals": True},
            "property": "enforcement_scope",
            "value": "frontend",
        },
        {
            "kind": "requires_contains",
            "path": "identifiers",
            "when": {"property": "frontend_enforcement", "equals": "always"},
            "property": "enforcement_scope",
            "value": "frontend",
        },
        {
            "kind": "relation_references",
            "paths": ["forbidden_frontend_casts", "forbidden_frontend_comparisons"],
            "properties": ["from_type", "to_type"],
            "values_path": "identifiers",
            "values_property": "typescript_type",
            "values_when": {"property": "generate_frontend_brand", "equals": True},
            "values_contains": {"property": "enforcement_scope", "value": "frontend"},
        },
    ]


def load_policy(path: Path = POLICY_PATH) -> SemanticTypesPolicy:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return SemanticTypesPolicy.model_validate(raw)


def _base_type(annotation: Any) -> Any:
    if isinstance(annotation, TypeAliasType):
        annotation = annotation.__value__
    if get_origin(annotation) is Annotated:
        return get_args(annotation)[0]
    return annotation


def _is_string_runtime_contract(annotation: Any) -> bool:
    base_type = _base_type(annotation)
    if base_type is str:
        return True
    if get_origin(base_type) not in {Union, types.UnionType}:
        return False
    args = get_args(base_type)
    return bool(args) and all(isinstance(arg, type) and issubclass(arg, StrEnum) for arg in args)


def validate_python_contract(policy: SemanticTypesPolicy) -> None:
    expected = {
        RuntimeRepresentation.UUID: uuid.UUID,
        RuntimeRepresentation.STRING: str,
        RuntimeRepresentation.INTEGER: int,
    }
    for item in policy.identifiers:
        if not item.applies_to_backend:
            continue
        annotation = getattr(identifiers, item.python_type, None)
        if annotation is None:
            annotation = getattr(runtime_cutover_identifiers, item.python_type, None)
        if annotation is None:
            raise ValueError(f"SEMTYP005: missing Python type {item.python_type}")
        if item.runtime == RuntimeRepresentation.STRING and _is_string_runtime_contract(annotation):
            TypeAdapter(annotation)
            continue
        if _base_type(annotation) is not expected[item.runtime]:
            raise ValueError(f"SEMTYP005: {item.python_type} does not use {item.runtime.value}")
        TypeAdapter(annotation)


def policy_hash(policy: SemanticTypesPolicy) -> str:
    payload = policy.model_dump_json(exclude_none=False)
    return hashlib.sha256(payload.encode()).hexdigest()


def build_policy_contract_artifact() -> dict[str, Any]:
    """Build the cross-runtime validation contract from the Pydantic policy models."""
    return {
        "artifact_version": 1,
        "source_model": "scripts.packages.semantic_types.models.SemanticTypesPolicy",
        "schema": SemanticTypesPolicy.model_json_schema(),
        "invariants": _policy_contract_invariants(),
    }


def render_policy_contract_artifact() -> str:
    return json.dumps(build_policy_contract_artifact(), indent=2, sort_keys=True) + "\n"


def policy_contract_digest() -> str:
    return hashlib.sha256(render_policy_contract_artifact().encode("utf-8")).hexdigest()


def render_policy_contract_digest() -> str:
    return f"{policy_contract_digest()}\n"


def build_artifact(policy: SemanticTypesPolicy) -> dict[str, Any]:
    validate_python_contract(policy)
    brands = [
        {
            "category": item.category,
            "python_type": item.python_type,
            "runtime": item.runtime.value,
            "typescript_type": item.typescript_type,
        }
        for item in policy.identifiers
        if item.generate_frontend_brand and item.applies_to_frontend
    ]
    return {
        "schema_version": policy.schema_version,
        "policy_sha256": policy_hash(policy),
        "frontend_brands": brands,
    }


def render_artifact(policy: SemanticTypesPolicy) -> str:
    return json.dumps(build_artifact(policy), indent=2, sort_keys=True) + "\n"


def render_frontend_brands(policy: SemanticTypesPolicy) -> str:
    artifact = build_artifact(policy)
    brands = artifact["frontend_brands"]
    uuid_brands = [brand for brand in brands if brand["runtime"] == "uuid"]
    integer_brands = [brand for brand in brands if brand["runtime"] == "integer"]
    string_brands = [brand for brand in brands if brand["runtime"] == "string"]
    type_names = [brand["typescript_type"] for brand in uuid_brands]
    type_union = " | ".join(f'"{name}"' for name in type_names)

    lines = [
        "// Generated by scripts/lint/py/contracts/check_semantic_type_policy.py. Do not edit.",
        f"// Policy SHA-256: {artifact['policy_sha256']}",
        "",
    ]
    if uuid_brands:
        lines += ['import { validate as isUuid } from "uuid";', ""]
    lines += [
        "declare const semanticIdentifierBrand: unique symbol;",
        "",
        "type SemanticIdentifier<TName extends string, TBase = string> = TBase & {",
        "  readonly [semanticIdentifierBrand]: TName;",
        "};",
        "",
    ]
    for brand in brands:
        if brand["runtime"] == "integer":
            lines.append(
                f'export type {brand["typescript_type"]} = SemanticIdentifier<"{brand["typescript_type"]}", number>;'
            )
        else:
            lines.append(f'export type {brand["typescript_type"]} = SemanticIdentifier<"{brand["typescript_type"]}">;')

    if uuid_brands:
        lines += [
            "",
            "type ValidatedUuid = string & { readonly __validatedUuid: unique symbol };",
            f"type UuidIdentifierType = {type_union};",
            "",
            "export class InvalidSemanticIdentifierError extends Error {",
            "  constructor(identifierType: UuidIdentifierType) {",
            "    super(`Invalid ${identifierType}`);",
            '    this.name = "InvalidSemanticIdentifierError";',
            "  }",
            "}",
            "",
            "const validateUuid = (value: string, identifierType: UuidIdentifierType): ValidatedUuid => {",
            "  if (!isUuid(value)) {",
            "    throw new InvalidSemanticIdentifierError(identifierType);",
            "  }",
            "  return value as ValidatedUuid;",
            "};",
        ]
        for brand in uuid_brands:
            name = brand["typescript_type"]
            lines.append(f"export const trusted{name} = (value: ValidatedUuid): {name} => value as unknown as {name};")
        for brand in uuid_brands:
            name = brand["typescript_type"]
            lines.append(
                f'export const parse{name} = (value: string): {name} => trusted{name}(validateUuid(value, "{name}"));'
            )

    for brand in integer_brands:
        name = brand["typescript_type"]
        python_type = next(
            item.python_type for item in policy.identifiers if item.typescript_type == brand["typescript_type"]
        )
        annotation = getattr(identifiers, python_type, None)
        minimum = TypeAdapter(annotation).json_schema().get("minimum", 0) if annotation is not None else 0
        lines += [
            "",
            f"export class Invalid{name}Error extends Error {{",
            "  constructor() {",
            f'    super("Invalid {name}");',
            f'    this.name = "Invalid{name}Error";',
            "  }",
            "}",
            "",
            f"export const trusted{name} = (value: number): {name} => value as unknown as {name};",
            f"export const parse{name} = (value: number): {name} => {{",
            f"  if (!Number.isInteger(value) || value < {minimum}) {{",
            f"    throw new Invalid{name}Error();",
            "  }",
            f"  return trusted{name}(value);",
            "};",
        ]

    for brand in string_brands:
        name = brand["typescript_type"]
        if name == "WireModelId":
            lines += [
                "",
                f"export class Invalid{name}Error extends Error {{",
                "  constructor() {",
                f'    super("Invalid {name}");',
                f'    this.name = "Invalid{name}Error";',
                "  }",
                "}",
                "",
                f"export const trusted{name} = (value: string): {name} => value as unknown as {name};",
                f"export const parse{name} = (value: string): {name} => {{",
                '  const slashIndex = value.indexOf("/");',
                '  const providerId = slashIndex === -1 ? "__default__" : value.slice(0, slashIndex);',
                "  const providerModelId = slashIndex === -1 ? value : value.slice(slashIndex + 1);",
                "  const segments = [providerId, providerModelId];",
                "  if (",
                "    segments.some(",
                "      (segment) => segment.length === 0 || segment !== segment.trim() || /\\p{Cc}/u.test(segment),",
                "    ) ||",
                '    providerId.includes("/") ||',
                '    providerId === "default" ||',
                '    (slashIndex !== -1 && providerId === "__default__") ||',
                '    providerModelId === "__default__"',
                "  ) {",
                f"    throw new Invalid{name}Error();",
                "  }",
                f"  return trusted{name}(value);",
                "};",
            ]
            continue
        if name == "WorkflowPresetId":
            pattern = "^[a-z0-9_-]+\\/[a-z0-9_-]+$"
        elif name == "ChatBoundaryKey":
            pattern = "^chat-boundary:.+"
        else:
            pattern = ".+"
        lines += [
            "",
            f"export class Invalid{name}Error extends Error {{",
            "  constructor() {",
            f'    super("Invalid {name}");',
            f'    this.name = "Invalid{name}Error";',
            "  }",
            "}",
            "",
            f"export const trusted{name} = (value: string): {name} => value as unknown as {name};",
            f"export const parse{name} = (value: string): {name} => {{",
            f"  if (!/{pattern}/.test(value)) {{",
            f"    throw new Invalid{name}Error();",
            "  }",
            f"  return trusted{name}(value);",
            "};",
        ]

    return "\n".join(lines) + "\n"


def check_artifact(
    policy_path: Path = POLICY_PATH,
    artifact_path: Path = ARTIFACT_PATH,
    frontend_brands_path: Path = FRONTEND_BRANDS_PATH,
    policy_contract_path: Path = POLICY_CONTRACT_ARTIFACT_PATH,
    policy_contract_digest_path: Path = POLICY_CONTRACT_DIGEST_PATH,
) -> list[str]:
    # frontend_brands_path is Biome-reformatted by `task build:setup:generate`, so only its
    # Policy SHA-256 header is checked here; exact text is verified by CI's git-diff check.
    try:
        policy = load_policy(policy_path)
        expected = render_artifact(policy)
        expected_hash = policy_hash(policy)
    except (OSError, ValueError, TypeError) as error:
        return [f"SEMTYP005: {error}"]
    if not artifact_path.exists():
        return [f"SEMTYP005: missing artifact {artifact_path}"]
    if artifact_path.read_text(encoding="utf-8") != expected:
        return [f"SEMTYP005: stale artifact {artifact_path}"]
    if not policy_contract_path.exists():
        return [f"SEMTYP005: missing artifact {policy_contract_path}"]
    if policy_contract_path.read_text(encoding="utf-8") != render_policy_contract_artifact():
        return [f"SEMTYP005: stale artifact {policy_contract_path}"]
    if not policy_contract_digest_path.exists():
        return [f"SEMTYP005: missing artifact {policy_contract_digest_path}"]
    if policy_contract_digest_path.read_text(encoding="utf-8") != render_policy_contract_digest():
        return [f"SEMTYP005: stale artifact {policy_contract_digest_path}"]
    if not frontend_brands_path.exists():
        return [f"SEMTYP005: missing artifact {frontend_brands_path}"]
    brands_text = frontend_brands_path.read_text(encoding="utf-8")
    if f"// Policy SHA-256: {expected_hash}" not in brands_text:
        return [f"SEMTYP005: stale artifact {frontend_brands_path}"]
    return []
