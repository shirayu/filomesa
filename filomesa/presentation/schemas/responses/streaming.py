"""Streaming response schemas."""

from typing import Any

from pydantic import BaseModel, Field

from filomesa.domain.value_objects.generation_record import (
    GenerationRequestSnapshot,
    GenerationResult,
    GenerationTelemetry,
)
from filomesa.domain.value_objects.identifiers import MessageId, SessionRevision
from filomesa.domain.value_objects.model_loading_stream_event import ModelLoadingStreamEvent
from filomesa.usecase.chat.persisted_chat_message_stream_payload import PersistedChatMessageStreamPayload
from filomesa.usecase.common.persisted_mutation_execution import PersistedMutationExecutionEvidence
from filomesa.usecase.common.persisted_mutation_policy import (
    PersistedMutationCallerKind,
    PersistedMutationConflictPolicy,
    PersistedMutationId,
    PersistedMutationRevisionBatonSource,
    PersistedMutationStepKind,
    PersistedMutationStreamKind,
)


class PersistedStreamMessageMetadata(BaseModel):
    """Canonical persisted-message identifiers emitted after a stream saves successfully."""

    id: MessageId = Field(description="Canonical persisted assistant message ID")
    parent_chat_message_id: MessageId | None = Field(
        default=None,
        description="Canonical parent message ID for the persisted assistant message",
    )
    continuation_source_message_id: MessageId | None = Field(
        default=None,
        description="Source assistant ID when it still exists after the continuation completes",
    )
    deleted_source_message_id: MessageId | None = Field(
        default=None,
        description="Deleted source assistant ID when delete_source_after_continue completed",
    )


class StreamingMetadataResponse(BaseModel):
    """Streaming metadata SSE frame with generation record split into three fields."""

    type: str = Field(default="metadata", description="Chunk type identifier")
    generation_request: GenerationRequestSnapshot | None = None
    generation_result: GenerationResult | None = None
    generation_telemetry: GenerationTelemetry | None = None
    persisted_chat_message: PersistedChatMessageStreamPayload | None = None
    persisted_message: PersistedStreamMessageMetadata | None = None
    session_revision: SessionRevision | None = Field(default=None)
    persistence_evidence: PersistedMutationExecutionEvidence | None = None
    evidence_by_step: dict[PersistedMutationStepKind, PersistedMutationExecutionEvidence] | None = None


def streaming_metadata_response_schema() -> dict[str, Any]:
    """Return an OpenAPI-safe inline schema for SSE metadata chunks."""
    uuid_schema = {"type": "string", "format": "uuid"}
    nullable_uuid_schema = {"anyOf": [uuid_schema, {"type": "null"}], "default": None}
    nullable_object_schema = {
        "anyOf": [{"type": "object", "additionalProperties": True}, {"type": "null"}],
        "default": None,
    }
    persisted_chat_message_schema = _inline_model_schema(PersistedChatMessageStreamPayload)
    evidence_schema = {
        "type": "object",
        "additionalProperties": False,
        "required": [
            "mutation_id",
            "persisted_step_kind",
            "conflict_policy",
            "source",
            "caller_kind",
            "session_id",
            "session_revision",
            "replayed",
        ],
        "properties": {
            "mutation_id": {"type": "string", "enum": [item.value for item in PersistedMutationId]},
            "persisted_step_kind": {"type": "string", "enum": [item.value for item in PersistedMutationStepKind]},
            "conflict_policy": {"type": "string", "enum": [item.value for item in PersistedMutationConflictPolicy]},
            "source": {"type": "string", "enum": [item.value for item in PersistedMutationRevisionBatonSource]},
            "caller_kind": {"type": "string", "enum": [item.value for item in PersistedMutationCallerKind]},
            "session_id": uuid_schema,
            "session_revision": {"type": "integer", "minimum": 1},
            "message_id": nullable_uuid_schema,
            "deleted_source_message_id": nullable_uuid_schema,
            "stream_kind": {
                "anyOf": [
                    {"type": "string", "enum": [item.value for item in PersistedMutationStreamKind]},
                    {"type": "null"},
                ],
                "default": None,
            },
            "replayed": {"type": "boolean"},
        },
    }
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["type"],
        "properties": {
            "type": {"type": "string", "const": "metadata", "default": "metadata"},
            "generation_request": nullable_object_schema,
            "generation_result": nullable_object_schema,
            "generation_telemetry": nullable_object_schema,
            "persisted_chat_message": {
                "anyOf": [persisted_chat_message_schema, {"type": "null"}],
                "default": None,
            },
            "persisted_message": {
                "anyOf": [
                    {
                        "type": "object",
                        "additionalProperties": False,
                        "required": ["id"],
                        "properties": {
                            "id": uuid_schema,
                            "parent_chat_message_id": nullable_uuid_schema,
                            "continuation_source_message_id": nullable_uuid_schema,
                            "deleted_source_message_id": nullable_uuid_schema,
                        },
                    },
                    {"type": "null"},
                ],
                "default": None,
            },
            "session_revision": {"anyOf": [{"type": "integer", "minimum": 1}, {"type": "null"}], "default": None},
            "persistence_evidence": {"anyOf": [evidence_schema, {"type": "null"}], "default": None},
            "evidence_by_step": {
                "anyOf": [
                    {
                        "type": "object",
                        "propertyNames": {"enum": [item.value for item in PersistedMutationStepKind]},
                        "additionalProperties": evidence_schema,
                    },
                    {"type": "null"},
                ],
                "default": None,
            },
        },
    }


_JsonSchemaValue = dict[str, Any] | list[Any] | str | int | float | bool | None


def _inline_model_schema(model: type[BaseModel]) -> dict[str, Any]:
    """Resolve a Pydantic model schema for the inline SSE OpenAPI contract."""
    schema = model.model_json_schema()
    definitions: dict[str, dict[str, Any]] = schema.get("$defs", {})
    resolved = _resolve_schema_value(schema, definitions, resolving=set())
    return resolved if isinstance(resolved, dict) else {}


def _resolve_schema_value(
    value: _JsonSchemaValue, definitions: dict[str, dict[str, Any]], *, resolving: set[str]
) -> _JsonSchemaValue:
    """Recursively inline `$ref` entries, keeping any sibling keys (e.g. `default`)."""
    if isinstance(value, list):
        return [_resolve_schema_value(item, definitions, resolving=resolving) for item in value]
    if not isinstance(value, dict):
        return value
    reference = value.get("$ref")
    if isinstance(reference, str) and reference.startswith("#/$defs/"):
        return _resolve_schema_reference(reference, value, definitions, resolving=resolving)
    return {
        key: _resolve_schema_value(item, definitions, resolving=resolving)
        for key, item in value.items()
        if key != "$defs"
    }


def _resolve_schema_reference(
    reference: str,
    value: dict[str, Any],
    definitions: dict[str, dict[str, Any]],
    *,
    resolving: set[str],
) -> dict[str, Any]:
    """Inline a single `$ref`, merging sibling keys over the resolved definition."""
    definition_name = reference.removeprefix("#/$defs/")
    if definition_name in resolving:
        return {}
    definition = definitions.get(definition_name)
    if definition is None:
        return {}
    resolving.add(definition_name)
    resolved = _resolve_schema_value(definition, definitions, resolving=resolving)
    resolving.remove(definition_name)
    siblings = {
        key: _resolve_schema_value(item, definitions, resolving=resolving)
        for key, item in value.items()
        if key not in ("$ref", "$defs")
    }
    return {**(resolved if isinstance(resolved, dict) else {}), **siblings}


def streaming_error_response_schema() -> dict[str, Any]:
    """Return the SSE error envelope using the shared HTTP error component."""
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["error"],
        "properties": {
            "error": {
                "allOf": [
                    {"$ref": "#/components/schemas/ErrorResponse"},
                    {
                        "type": "object",
                        "required": ["type"],
                        "properties": {
                            "type": {
                                "$ref": "#/components/schemas/StreamingErrorType",
                            }
                        },
                    },
                ]
            }
        },
    }


def model_loading_stream_event_schema() -> dict[str, Any]:
    """Return the model-loading progress event schema used in chat SSE streams."""
    return ModelLoadingStreamEvent.model_json_schema()


def streaming_response_schema() -> dict[str, Any]:
    """Return the union of chat SSE metadata, loading, and structured error frames."""
    return {
        "oneOf": [
            streaming_metadata_response_schema(),
            model_loading_stream_event_schema(),
            streaming_error_response_schema(),
        ],
        "description": "Server-Sent Events stream containing metadata, model-loading, or error chunks",
    }
