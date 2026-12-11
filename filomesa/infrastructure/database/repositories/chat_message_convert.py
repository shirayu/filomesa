from typing import Any

from filomesa.domain.entities.chat_message import ChatMessage as DomainChatMessage
from filomesa.domain.value_objects.content_part import ContentPart
from filomesa.domain.value_objects.content_part_operations import normalize_part_ids, parse_content_part
from filomesa.domain.value_objects.generation_record import (
    GenerationRequestSnapshot,
    GenerationResult,
    GenerationTelemetry,
    normalize_finish_reason,
)
from filomesa.domain.value_objects.message_role import MessageRole as DomainMessageRole
from filomesa.domain.value_objects.source_delete_replay import SourceDeleteContinuationReplaySnapshot
from filomesa.infrastructure.database.models import ChatMessage as InfraChatMessage


def _generation_result_from_json(raw: dict[str, Any] | None) -> GenerationResult | None:
    """Read a persisted generation_result, mapping out-of-vocabulary finish reasons to ``other``.

    The input dict is not mutated and nothing is written back.
    """
    if not raw:
        return None
    finish_reason = raw.get("finish_reason")
    normalized = normalize_finish_reason(finish_reason) if isinstance(finish_reason, str) else None
    return GenerationResult(**{**raw, "finish_reason": normalized})  # pyright: ignore[reportArgumentType]  # dict unpacked from JSONB is compatible at runtime


def convert_message_to_domain_entity(infra_message: InfraChatMessage) -> DomainChatMessage:
    raw_parts: list[Any] = infra_message.parts if infra_message.parts else []  # pyright: ignore[reportUnknownVariableType]  # JSONB returns untyped list
    normalized_parts = normalize_part_ids(raw_parts, infra_message.id)
    parts: list[ContentPart] = [parse_content_part(raw) for raw in normalized_parts]

    raw_gen_request: dict[str, Any] | None = infra_message.generation_request  # pyright: ignore[reportUnknownVariableType]  # JSONB returns untyped dict
    raw_gen_result: dict[str, Any] | None = infra_message.generation_result  # pyright: ignore[reportUnknownVariableType]  # JSONB returns untyped dict
    raw_gen_telemetry: dict[str, Any] | None = infra_message.generation_telemetry  # pyright: ignore[reportUnknownVariableType]  # JSONB returns untyped dict

    generation_request = GenerationRequestSnapshot(**raw_gen_request) if raw_gen_request else None  # pyright: ignore[reportArgumentType]  # dict unpacked from JSONB is compatible at runtime
    generation_result = _generation_result_from_json(raw_gen_result)  # pyright: ignore[reportArgumentType]  # dict unpacked from JSONB is compatible at runtime
    generation_telemetry = GenerationTelemetry(**raw_gen_telemetry) if raw_gen_telemetry else None  # pyright: ignore[reportArgumentType]  # dict unpacked from JSONB is compatible at runtime

    raw_replay_snapshot: dict[str, Any] | None = infra_message.deleted_source_replay_snapshot  # pyright: ignore[reportUnknownVariableType]  # JSONB returns untyped dict
    deleted_source_replay_snapshot = (
        SourceDeleteContinuationReplaySnapshot.model_validate(raw_replay_snapshot) if raw_replay_snapshot else None
    )

    return DomainChatMessage(
        id=infra_message.id,
        role=DomainMessageRole(infra_message.role.value),
        parts=parts,
        continuation_source_message_id=infra_message.continuation_source_message_id,
        deleted_source_message_id=infra_message.deleted_source_message_id,
        deleted_source_replay_snapshot=deleted_source_replay_snapshot,
        edited_source_message_id=infra_message.edited_source_message_id,
        session_id=infra_message.session_id,
        user_id=infra_message.user_id,
        parent_chat_message_id=infra_message.parent_chat_message_id,
        created_at=infra_message.created_at,
        generation_request=generation_request,
        generation_result=generation_result,
        generation_telemetry=generation_telemetry,
    )
