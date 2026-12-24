"""Render frontend runtime constants for API contracts."""

from __future__ import annotations

import json

from filomesa.domain.constants import (
    ChatTitleValidationSettings,
    SecuritySettings,
    UserSettingDefaults,
)
from filomesa.domain.errors.codes import (
    LLM_ERROR_CATEGORY_FALLBACK_CODE,
    AuthErrorCode,
    ChatErrorCode,
    DatabaseErrorCode,
    ExternalApiErrorCode,
    MediaErrorCode,
    ProviderErrorCode,
    ServerErrorCode,
    SetupErrorCode,
    ValidationErrorCode,
)
from filomesa.domain.value_objects.auth_status import AuthStatus
from filomesa.domain.value_objects.chat_params import ChatParams as DomainChatParams
from filomesa.domain.value_objects.chat_params import JsonSchemaType
from filomesa.domain.value_objects.chat_prompt_config import HistoryMessageSelection
from filomesa.domain.value_objects.content_part import TEMPORARY_EXPIRE_PART_TYPES, ContentPartType
from filomesa.domain.value_objects.cross_tab_event import (
    ChatSessionChangedMutation,
    ChatSessionGenerationPhase,
    CrossTabEventType,
)
from filomesa.domain.value_objects.generation_record import FinishReason, GenerationFailureSource, StreamFailurePhase
from filomesa.domain.value_objects.media_constraints import (
    AUDIO_MAX_BYTES,
    AUDIO_MAX_PER_MESSAGE,
    IMAGE_MAX_BYTES,
    IMAGE_MAX_PER_MESSAGE,
    IMAGE_TOTAL_MAX_BYTES,
    MIME_TO_EXT,
    AudioMimeType,
    ImageMimeType,
)
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.model_selector_settings import ModelSelectorSettings
from filomesa.domain.value_objects.provider_request_patch_mode import ProviderRequestPatchMode
from filomesa.domain.value_objects.reasoning_effort import DEFAULT_SELECTABLE_REASONING_EFFORTS, ReasoningEffort
from filomesa.domain.value_objects.streaming_error import (
    STREAMING_ERROR_CONTEXT_PAIRED_KEYS,
    STREAMING_ERROR_CONTEXT_VALUE_KINDS,
    STREAMING_ERROR_DETAIL_MAX_LENGTH,
)
from filomesa.domain.value_objects.system_one import (
    SYSTEM_ONE_MAX_CHOICE_OPTIONS,
    SYSTEM_ONE_MAX_QUESTIONS,
    SYSTEM_ONE_MAX_SCORE_LEVELS,
    SYSTEM_ONE_MIN_SCORE_LEVELS,
    SystemOneQuestionType,
)
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.domain.value_objects.user_setting_enums import ChatExportScope, SessionOpenScrollPosition
from filomesa.presentation.constants import AuthHeaderName
from filomesa.presentation.schemas.responses.admin import SettingApplyState
from scripts.generate.api_contracts.chat_export_filename_renderer import render_chat_export_filename_contract
from scripts.generate.api_contracts.enum_renderer import render_enum_object as _render_enum_object
from scripts.generate.api_contracts.setting_defaults_renderer import render_user_setting_defaults

try:
    from scripts.generate.api_contracts.durable_runtime_renderer import render_durable_runtime_contracts
    from scripts.generate.api_contracts.media_cleanup_renderer import render_media_cleanup_contracts
    from scripts.generate.api_contracts.media_settings_renderer import render_media_setting_contracts
    from scripts.generate.api_contracts.password_requirements_renderer import render_password_requirement_contracts
    from scripts.generate.api_contracts.persisted_mutation_renderer import render_persisted_mutation_contracts
    from scripts.generate.api_contracts.provider_contracts_renderer import render_provider_contracts
except ModuleNotFoundError:
    from durable_runtime_renderer import render_durable_runtime_contracts
    from media_cleanup_renderer import render_media_cleanup_contracts
    from media_settings_renderer import render_media_setting_contracts
    from password_requirements_renderer import render_password_requirement_contracts
    from persisted_mutation_renderer import render_persisted_mutation_contracts
    from provider_contracts_renderer import render_provider_contracts

_ERROR_CODE_ENUMS = (
    ("AUTH_ERROR_CODE", "AuthErrorCode", AuthErrorCode),
    ("CHAT_ERROR_CODE", "ChatErrorCode", ChatErrorCode),
    ("DATABASE_ERROR_CODE", "DatabaseErrorCode", DatabaseErrorCode),
    ("EXTERNAL_API_ERROR_CODE", "ExternalApiErrorCode", ExternalApiErrorCode),
    ("PROVIDER_ERROR_CODE", "ProviderErrorCode", ProviderErrorCode),
    ("VALIDATION_ERROR_CODE", "ValidationErrorCode", ValidationErrorCode),
    ("SERVER_ERROR_CODE", "ServerErrorCode", ServerErrorCode),
    ("MEDIA_ERROR_CODE", "MediaErrorCode", MediaErrorCode),
    ("SETUP_ERROR_CODE", "SetupErrorCode", SetupErrorCode),
)


def _render_values_export(object_name: str, values_name: str, type_name: str) -> str:
    return f"export const {values_name} = Object.values({object_name}) as readonly {type_name}[];"


def _render_ts_literal(value: object) -> str:
    return json.dumps(value, ensure_ascii=True, sort_keys=True)


def _render_model_selector_defaults() -> list[str]:
    lines: list[str] = ["export const MODEL_SELECTOR_SETTINGS_DEFAULTS = {"]
    for key, value in ModelSelectorSettings().model_dump(mode="json").items():
        lines.append(f"  {key}: {_render_ts_literal(value)},")
    return [*lines, "} satisfies ModelSelectorSettings;", ""]


def _field_constraint_value(metadata: object, attribute_name: str) -> float | int | None:
    value = getattr(metadata, attribute_name, None)
    if isinstance(value, int | float):
        return value
    return None


def _render_chat_param_constraints() -> list[str]:
    constraint_items: list[tuple[str, float | int | None, float | int | None, object]] = []
    for field_name, field_info in DomainChatParams.model_fields.items():
        minimum = None
        maximum = None
        for metadata in field_info.metadata:
            minimum = _field_constraint_value(metadata, "ge") if minimum is None else minimum
            maximum = _field_constraint_value(metadata, "le") if maximum is None else maximum
        if minimum is None and maximum is None:
            continue
        constraint_items.append((field_name, minimum, maximum, field_info.default))

    lines = [
        "export type ChatParamConstraintKey = keyof Pick<",
        "  ChatParams,",
    ]
    for index, (field_name, _, _, _) in enumerate(constraint_items):
        prefix = "  " if index == 0 else "  | "
        lines.append(f'{prefix}"{field_name}"')
    lines.extend(
        [
            ">;",
            "",
            "export type ChatParamConstraint = {",
            "  min?: number;",
            "  max?: number;",
            "  defaultValue: number | null;",
            "};",
            "",
            "export const CHAT_PARAM_CONSTRAINTS = {",
        ]
    )
    for field_name, minimum, maximum, default in constraint_items:
        lines.append(f"  {field_name}: {{")
        if minimum is not None:
            lines.append(f"    min: {_render_ts_literal(minimum)},")
        if maximum is not None:
            lines.append(f"    max: {_render_ts_literal(maximum)},")
        lines.append(f"    defaultValue: {_render_ts_literal(default)},")
        lines.append("  },")
    lines.extend(["} satisfies Record<ChatParamConstraintKey, ChatParamConstraint>;", ""])
    return lines


def _render_chat_title_contracts() -> list[str]:
    return [
        f"export const CHAT_TITLE_MAX_LENGTH = {ChatTitleValidationSettings.MAX_LENGTH} as const;",
        "",
    ]


def _render_streaming_error_contracts() -> list[str]:
    lines = [
        f"export const STREAMING_ERROR_DETAIL_MAX_LENGTH = {STREAMING_ERROR_DETAIL_MAX_LENGTH} as const;",
        "",
        "export const STREAMING_ERROR_CONTEXT_VALUE_KINDS = {",
    ]
    for key, kind in STREAMING_ERROR_CONTEXT_VALUE_KINDS.items():
        lines.append(f"  {key.value}: {_render_ts_literal(kind.value)},")
    lines.extend(
        [
            "} as const;",
            "",
            "export const STREAMING_ERROR_CONTEXT_PAIRED_KEYS = [",
        ]
    )
    lines.extend(f"  {_render_ts_literal(key.value)}," for key in STREAMING_ERROR_CONTEXT_PAIRED_KEYS)
    lines.extend(["] as const satisfies readonly (keyof typeof STREAMING_ERROR_CONTEXT_VALUE_KINDS)[];", ""])
    return lines


def _render_auth_defaults() -> list[str]:
    return [
        "export const AUTH_SETTINGS_DEFAULTS = {",
        f"  accessSessionExpireSeconds: {SecuritySettings.ACCESS_SESSION_EXPIRE_SECONDS},",
        f"  refreshTokenExpireSeconds: {SecuritySettings.REFRESH_TOKEN_EXPIRE_SECONDS},",
        "} as const;",
        "",
    ]


def _render_auth_transport_contracts() -> list[str]:
    return [
        f"export const AUTH_CSRF_HEADER_NAME = {_render_ts_literal(AuthHeaderName.CSRF_TOKEN.value)} as const;",
        "export type AuthCsrfHeaderName = typeof AUTH_CSRF_HEADER_NAME;",
        "",
    ]


def _render_error_fallback_contracts() -> list[str]:
    lines = [
        "export const LLM_ERROR_CATEGORY_FALLBACK_CODE = {",
    ]
    for category, error_code in LLM_ERROR_CATEGORY_FALLBACK_CODE.items():
        lines.append(f"  {_render_ts_literal(category.value)}: {_render_ts_literal(error_code.value)},")
    lines.extend(["} as const satisfies Partial<Record<ErrorCategory, ApiErrorCode>>;", ""])
    return lines


def _render_error_code_union() -> list[str]:
    type_names = " | ".join(type_name for _, type_name, _ in _ERROR_CODE_ENUMS)
    return [f"export type ErrorCode = {type_names};", ""]


def _render_system_one_limits() -> list[str]:
    return [
        f"export const SYSTEM_ONE_MAX_QUESTIONS = {SYSTEM_ONE_MAX_QUESTIONS} as const;",
        f"export const SYSTEM_ONE_MAX_CHOICE_OPTIONS = {SYSTEM_ONE_MAX_CHOICE_OPTIONS} as const;",
        f"export const SYSTEM_ONE_MIN_SCORE_LEVELS = {SYSTEM_ONE_MIN_SCORE_LEVELS} as const;",
        f"export const SYSTEM_ONE_MAX_SCORE_LEVELS = {SYSTEM_ONE_MAX_SCORE_LEVELS} as const;",
        "",
    ]


def _render_user_setting_input_constraints() -> list[str]:
    return [
        "export const USER_SETTING_INPUT_CONSTRAINTS = {",
        "  title_generation_context_max_chars: {",
        f"    min: {UserSettingDefaults.MIN_TITLE_GENERATION_CONTEXT_MAX_CHARS},",
        f"    max: {UserSettingDefaults.MAX_TITLE_GENERATION_CONTEXT_MAX_CHARS},",
        "    step: 1,",
        "  },",
        "} as const;",
        "",
    ]


def _render_temporary_expire_part_types() -> list[str]:
    references = ", ".join(f"CONTENT_PART_TYPE.{part_type.name}" for part_type in TEMPORARY_EXPIRE_PART_TYPES)
    return [f"export const TEMPORARY_EXPIRE_PART_TYPES = [{references}] as const;", ""]


def render_file() -> str:
    lines = [
        "// This file is auto-generated by scripts/generate/api_contracts/generate_api_contracts.py",
        "",
        "import type {",
        "  AttachmentsSettingsGroup,",
        "  ChatParams,",
        "  ErrorCategory,",
        "  ErrorCode as ApiErrorCode,",
        "  ModelSelectorSettings,",
        "  ProviderResponse,",
        "  UserSettingResponse,",
        "  UserSettingsResponseGroups,",
        '} from "./types.gen";',
        "import {",
        "  trustedByteSize,",
        "  trustedDurationSeconds,",
        "  type ActionId,",
        "  type ByteSize,",
        "  type MessageId,",
        "  type RequestCorrelationId,",
        "  type SessionId,",
        "  type SessionRevision,",
        '} from "../semantic-types.gen";',
        "",
    ]
    for object_name, type_name, values in _ERROR_CODE_ENUMS:
        lines.extend(_render_enum_object(object_name, type_name, values))
    lines.extend(_render_error_code_union())
    lines.extend(_render_error_fallback_contracts())
    lines.extend(_render_enum_object("SETTING_APPLY_STATE", "SettingApplyState", SettingApplyState))
    lines.extend(_render_enum_object("USER_ROLE", "UserRole", UserRole))
    lines.append(_render_values_export("USER_ROLE", "USER_ROLE_VALUES", "UserRole"))
    lines.append("")
    lines.extend(_render_enum_object("MESSAGE_ROLE", "MessageRole", MessageRole))
    lines.append(_render_values_export("MESSAGE_ROLE", "MESSAGE_ROLE_VALUES", "MessageRole"))
    lines.append("")
    lines.extend(_render_enum_object("HISTORY_MESSAGE_SELECTION", "HistoryMessageSelection", HistoryMessageSelection))
    lines.append("")
    lines.extend(_render_enum_object("FINISH_REASON", "FinishReason", FinishReason))
    lines.append(_render_values_export("FINISH_REASON", "FINISH_REASON_VALUES", "FinishReason"))
    lines.append("")
    lines.extend(_render_enum_object("GENERATION_FAILURE_SOURCE", "GenerationFailureSource", GenerationFailureSource))
    lines.extend(_render_enum_object("STREAM_FAILURE_PHASE", "StreamFailurePhase", StreamFailurePhase))
    lines.extend(
        _render_enum_object("PROVIDER_REQUEST_PATCH_MODE", "ProviderRequestPatchMode", ProviderRequestPatchMode)
    )
    lines.append(
        _render_values_export(
            "PROVIDER_REQUEST_PATCH_MODE", "PROVIDER_REQUEST_PATCH_MODE_VALUES", "ProviderRequestPatchMode"
        )
    )
    lines.append("")
    lines.extend(_render_enum_object("CONTENT_PART_TYPE", "ContentPartType", ContentPartType))
    lines.extend(_render_enum_object("JSON_SCHEMA_TYPE", "JsonSchemaType", JsonSchemaType, source_type_name="string"))
    lines.extend(_render_enum_object("SYSTEM_ONE_QUESTION_TYPE", "SystemOneQuestionType", SystemOneQuestionType))
    lines.extend(_render_system_one_limits())
    lines.extend(_render_enum_object("REASONING_EFFORT", "ReasoningEffort", ReasoningEffort))
    lines.append(_render_values_export("REASONING_EFFORT", "REASONING_EFFORT_VALUES", "ReasoningEffort"))
    lines.append("")
    default_efforts = ", ".join(f"REASONING_EFFORT.{effort.name}" for effort in DEFAULT_SELECTABLE_REASONING_EFFORTS)
    lines.append(
        f"export const DEFAULT_SELECTABLE_REASONING_EFFORTS: readonly ReasoningEffort[] = [{default_efforts}];"
    )
    lines.append("")
    lines.extend(
        _render_enum_object("SESSION_OPEN_SCROLL_POSITION", "SessionOpenScrollPosition", SessionOpenScrollPosition)
    )
    lines.append(
        _render_values_export(
            "SESSION_OPEN_SCROLL_POSITION", "SESSION_OPEN_SCROLL_POSITION_VALUES", "SessionOpenScrollPosition"
        )
    )
    lines.append("")
    lines.extend(_render_enum_object("CHAT_EXPORT_SCOPE", "ChatExportScope", ChatExportScope))
    lines.append(_render_values_export("CHAT_EXPORT_SCOPE", "CHAT_EXPORT_SCOPE_VALUES", "ChatExportScope"))
    lines.append("")
    lines.extend(_render_temporary_expire_part_types())
    lines.extend(render_durable_runtime_contracts())
    lines.extend(render_persisted_mutation_contracts())
    lines.extend(_render_chat_param_constraints())
    lines.extend(render_chat_export_filename_contract())
    lines.extend(_render_chat_title_contracts())
    lines.extend(_render_streaming_error_contracts())
    lines.extend(render_password_requirement_contracts())
    lines.extend(render_media_setting_contracts())
    lines.extend(render_provider_contracts())
    lines.extend(render_user_setting_defaults())
    lines.extend(_render_user_setting_input_constraints())
    lines.extend(_render_model_selector_defaults())
    lines.extend(_render_auth_transport_contracts())
    lines.extend(_render_enum_object("AUTH_STATUS", "AuthStatus", AuthStatus, source_type_name="string"))
    lines.extend(_render_auth_defaults())
    lines.extend(
        _render_enum_object("CROSS_TAB_EVENT_TYPE", "CrossTabEventType", CrossTabEventType, source_type_name="string")
    )
    lines.extend(
        _render_enum_object(
            "CHAT_SESSION_CHANGED_MUTATION",
            "ChatSessionChangedMutation",
            ChatSessionChangedMutation,
            source_type_name="string",
        )
    )
    lines.extend(
        _render_enum_object(
            "CHAT_SESSION_GENERATION_PHASE",
            "ChatSessionGenerationPhase",
            ChatSessionGenerationPhase,
            source_type_name="string",
        )
    )
    lines.extend(render_media_cleanup_contracts())

    lines.append("export const IMAGE_MIME_TYPE = {")
    for item in ImageMimeType:
        lines.append(f'  {item.name}: "{item.value}",')
    lines.extend(["} as const;", ""])

    lines.append("export const AUDIO_MIME_TYPE = {")
    for item in AudioMimeType:
        lines.append(f'  {item.name}: "{item.value}",')
    lines.extend(["} as const;", ""])

    lines.extend(
        [
            f"export const IMAGE_MAX_BYTES = trustedByteSize({IMAGE_MAX_BYTES});",
            f"export const IMAGE_TOTAL_MAX_BYTES = trustedByteSize({IMAGE_TOTAL_MAX_BYTES});",
            f"export const AUDIO_MAX_BYTES = trustedByteSize({AUDIO_MAX_BYTES});",
            "",
            f"export const IMAGE_MAX_PER_MESSAGE = {IMAGE_MAX_PER_MESSAGE} as const;",
            f"export const AUDIO_MAX_PER_MESSAGE = {AUDIO_MAX_PER_MESSAGE} as const;",
            "",
        ]
    )

    lines.append("export const EXT_FROM_MIME = {")
    for mime, ext in MIME_TO_EXT.items():
        lines.append(f'  "{mime}": "{ext}",')
    lines.extend(["} as const satisfies Record<string, string>;", ""])

    return "\n".join(lines) + "\n"
