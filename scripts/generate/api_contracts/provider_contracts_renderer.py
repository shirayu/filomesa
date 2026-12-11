"""Render provider frontend API contracts."""

from __future__ import annotations

import json

from filomesa.domain.entities.provider_config import RESERVED_PROVIDER_IDS
from filomesa.domain.value_objects.llama_swap_version import LLAMA_SWAP_MINIMUM_SUPPORTED_VERSION
from filomesa.domain.value_objects.provider_preset import PROVIDER_PRESETS
from filomesa.domain.value_objects.provider_type import ProviderType
from filomesa.presentation.schemas.requests.provider import CreateProviderRequest
from filomesa.presentation.schemas.responses.provider import ProviderResponse
from scripts.generate.api_contracts.enum_renderer import render_enum_object as _render_enum_object

_PROVIDER_DEFAULT_FIELDS = (
    "timeout_seconds",
    "model_management_url",
    "stream_first_token_timeout_seconds",
    "stream_inter_chunk_timeout_seconds",
    "stream_model_load_timeout_seconds",
    "is_active",
)
_DURATION_SECONDS_FIELDS = frozenset(
    {
        "timeout_seconds",
        "stream_first_token_timeout_seconds",
        "stream_inter_chunk_timeout_seconds",
        "stream_model_load_timeout_seconds",
    }
)


def _render_values_export(object_name: str, values_name: str, type_name: str) -> str:
    return f"export const {values_name} = Object.values({object_name}) as readonly {type_name}[];"


def _render_ts_literal(value: object) -> str:
    return json.dumps(value, ensure_ascii=True, sort_keys=True)


def _render_provider_duration(field_name: str, value: object) -> str:
    literal = _render_ts_literal(value)
    return f"trustedDurationSeconds({literal})" if field_name in _DURATION_SECONDS_FIELDS else literal


def _field_bound(field_name: str, attribute_name: str) -> int | float:
    field_info = CreateProviderRequest.model_fields[field_name]
    if attribute_name == "ge":
        metadata_attributes = ("ge", "gt")
    elif attribute_name == "le":
        metadata_attributes = ("le", "lt")
    else:
        metadata_attributes = (attribute_name,)
    bounds: list[int | float] = []
    for metadata in field_info.metadata:
        for candidate in metadata_attributes:
            value = getattr(metadata, candidate, None)
            if isinstance(value, int | float):
                if candidate == "gt":
                    value += 1
                elif candidate == "lt":
                    value -= 1
                bounds.append(value)
    if not bounds:
        raise ValueError(f"CreateProviderRequest.{field_name} has no {attribute_name} constraint")
    return max(bounds) if attribute_name in {"ge", "min_length"} else min(bounds)


def render_provider_contracts() -> list[str]:
    lines: list[str] = []
    reserved_ids = ", ".join(_render_ts_literal(provider_id) for provider_id in sorted(RESERVED_PROVIDER_IDS))
    lines.extend(
        [
            f"export const RESERVED_PROVIDER_IDS: readonly string[] = [{reserved_ids}];",
            "",
        ]
    )
    lines.extend(_render_enum_object("PROVIDER_TYPE", "ProviderType", ProviderType))
    lines.append(_render_values_export("PROVIDER_TYPE", "PROVIDER_TYPE_VALUES", "ProviderType"))
    lines.append("")
    lines.extend(
        [
            "export type ProviderContractDefaults = Pick<",
            "  ProviderResponse,",
            '  "timeout_seconds"',
            '  | "model_management_url"',
            '  | "stream_first_token_timeout_seconds"',
            '  | "stream_inter_chunk_timeout_seconds"',
            '  | "stream_model_load_timeout_seconds"',
            '  | "is_active"',
            ">;",
            "",
            "export const PROVIDER_DEFAULTS = {",
        ]
    )
    for field_name in _PROVIDER_DEFAULT_FIELDS:
        default = ProviderResponse.model_fields[field_name].default
        lines.append(f"  {field_name}: {_render_provider_duration(field_name, default)},")
    lines.extend(["} satisfies ProviderContractDefaults;", ""])
    lines.extend(
        [
            "export type ProviderRequestConstraintContract = {",
            "  name: { minLength: number; maxLength: number };",
            "  timeout_seconds: {",
            '    min: import("../semantic-types.gen").DurationSeconds;',
            '    max: import("../semantic-types.gen").DurationSeconds;',
            "  };",
            "};",
            "",
            "export const PROVIDER_REQUEST_CONSTRAINTS = {",
            (
                "  name: { minLength: "
                f"{_field_bound('name', 'min_length')}, maxLength: {_field_bound('name', 'max_length')} }},"
            ),
            (
                "  timeout_seconds: { min: "
                f"trustedDurationSeconds({_field_bound('timeout_seconds', 'ge')}), max: "
                f"trustedDurationSeconds({_field_bound('timeout_seconds', 'le')}) }},"
            ),
            "} satisfies ProviderRequestConstraintContract;",
            "",
            "export const LLAMA_SWAP_MINIMUM_SUPPORTED_VERSION = "
            f"{_render_ts_literal(LLAMA_SWAP_MINIMUM_SUPPORTED_VERSION)} as const;",
            "",
        ]
    )
    lines.extend(
        [
            "export type ProviderPreset = {",
            "  providerType: ProviderType;",
            "  displayNameKey: string;",
            "  baseUrl: string;",
            "  modelManagementUrl: string | null;",
            '  timeout_seconds: import("../semantic-types.gen").DurationSeconds;',
            "};",
            "",
            "export const PROVIDER_PRESETS = [",
        ]
    )
    for preset in PROVIDER_PRESETS:
        lines.extend(
            [
                "  {",
                f"    providerType: {_render_ts_literal(preset.provider_type.value)},",
                f"    displayNameKey: {_render_ts_literal(preset.display_name_key)},",
                f"    baseUrl: {_render_ts_literal(preset.base_url)},",
                f"    modelManagementUrl: {_render_ts_literal(preset.model_management_url)},",
                f"    timeout_seconds: trustedDurationSeconds({preset.timeout_seconds}),",
                "  },",
            ]
        )
    lines.extend(["] as const satisfies readonly ProviderPreset[];", ""])
    return lines
