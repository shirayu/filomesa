"""Shared mappers for presentation response schemas."""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime
from typing import Any

from filomesa.domain.auth.models import ApiKeyInfo
from filomesa.domain.entities.api_key import ApiKey
from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ServerErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.content_part import (
    ContentPart,
    DecisionInputPart,
    DecisionOutputPart,
    ImagePart,
    InputAudioPart,
    OutputAudioPart,
    ReasoningPart,
    TextAttachmentPart,
    TextPart,
)
from filomesa.domain.value_objects.identifiers import MediaAssetId
from filomesa.domain.value_objects.media_asset import MediaAssetPartMetadata, MediaRepresentation
from filomesa.domain.value_objects.workflow_execution_history_models import (
    WorkflowExecutionRecord,
    WorkflowExecutionStepRecord,
)
from filomesa.presentation.media_urls import media_content_url
from filomesa.presentation.schemas.requests.chat import (
    SaveChatMessageRequest,
    SaveContentPartRequest,
    SaveImagePartRequest,
    SaveInputAudioPartRequest,
)
from filomesa.presentation.schemas.responses.chat import (
    ChatMessageResponse,
    ChatSessionResponse,
    CrossSessionSearchChatMessageResult,
    SearchChatMessageResult,
)
from filomesa.presentation.schemas.responses.workflow import (
    WorkflowExecutionLogEntryResponse,
    WorkflowExecutionRecordResponse,
    WorkflowExecutionStepRecordResponse,
)
from filomesa.usecase.common.workflow_execution_models import WorkflowExecutionLogEntry


def build_api_key_info(api_key: ApiKey, *, created_by_username: str | None = None) -> ApiKeyInfo:
    """Build an ApiKeyInfo payload from the ApiKey domain object."""
    return ApiKeyInfo(
        id=api_key.id or uuid.uuid4(),
        name=api_key.name,
        scope=api_key.scope,
        is_active=api_key.is_active,
        last_used_at=api_key.last_used_at,
        expires_at=api_key.expires_at,
        created_at=api_key.created_at or datetime.now(UTC),
        created_by=api_key.created_by,
        created_by_username=created_by_username,
    )


def build_api_key_info_list(
    api_keys: Iterable[tuple[ApiKey, str | None]] | Iterable[ApiKey],
) -> list[ApiKeyInfo]:
    """Build a list of ApiKeyInfo payloads from ApiKey domain objects."""
    items: list[ApiKeyInfo] = []
    for item in api_keys:
        if isinstance(item, tuple):
            api_key, username = item
        else:
            api_key, username = item, None
        items.append(build_api_key_info(api_key, created_by_username=username))
    return items


def build_chat_session_response(session: ChatSession) -> ChatSessionResponse:
    """Build a ChatSessionResponse from a ChatSession domain object."""
    return ChatSessionResponse(
        id=session.id,
        user_id=session.user_id,
        title=session.title,
        created_at=session.created_at,
        last_activity=session.last_activity,
        revision=session.revision,
        metadata=session.metadata,
        preview=session.preview,
    )


def build_chat_session_response_list(sessions: Iterable[ChatSession]) -> list[ChatSessionResponse]:
    """Build a list of ChatSessionResponse payloads from ChatSession objects."""
    return [build_chat_session_response(session) for session in sessions]


def _convert_part(
    part: ContentPart, media_part_metadata: Mapping[MediaAssetId, MediaAssetPartMetadata]
) -> dict[str, Any]:
    if not isinstance(part, (ImagePart, InputAudioPart)):
        return part.model_dump()

    metadata = media_part_metadata.get(part.media_asset_id)
    if metadata is None:
        raise AppException(
            ServerErrorCode.INTERNAL_ERROR,
            f"Missing media metadata for asset {part.media_asset_id} while building a message response",
        )
    return {
        **part.model_dump(),
        "filename": metadata.filename,
        "original_size_bytes": metadata.original_size_bytes,
        "display_url": media_content_url(part.media_asset_id, MediaRepresentation.DISPLAY),
        "full_url": media_content_url(part.media_asset_id, MediaRepresentation.FULL),
        "download_url": media_content_url(part.media_asset_id, MediaRepresentation.DOWNLOAD),
    }


async def build_chat_message_response(
    message: ChatMessage,
    media_part_metadata: Mapping[MediaAssetId, MediaAssetPartMetadata],
) -> ChatMessageResponse:
    """Build a ChatMessageResponse from a ChatMessage domain object."""
    if message.id is None:
        raise AppException(ServerErrorCode.INTERNAL_ERROR, "Cannot build a response for a message without an ID")
    parts: list[Any] = [_convert_part(part, media_part_metadata) for part in message.parts]
    return ChatMessageResponse(
        id=message.id,
        role=message.role,
        parts=parts,
        session_id=message.session_id,
        user_id=message.user_id,
        parent_chat_message_id=message.parent_chat_message_id,
        continuation_source_message_id=message.continuation_source_message_id,
        deleted_source_message_id=message.deleted_source_message_id,
        edited_source_message_id=message.edited_source_message_id,
        created_at=message.created_at,
        generation_request=message.generation_request,
        generation_result=message.generation_result,
        generation_telemetry=message.generation_telemetry,
    )


async def build_chat_message_response_list(
    messages: Iterable[ChatMessage],
    media_part_metadata: Mapping[MediaAssetId, MediaAssetPartMetadata],
) -> list[ChatMessageResponse]:
    """Build a list of ChatMessageResponse payloads from ChatMessage objects."""
    return [await build_chat_message_response(message, media_part_metadata) for message in messages]


async def build_search_chat_message_result(
    message: ChatMessage,
    media_part_metadata: Mapping[MediaAssetId, MediaAssetPartMetadata],
) -> SearchChatMessageResult:
    """Build a SearchChatMessageResult, pairing the response with its search-index snippet."""
    return SearchChatMessageResult(
        message=await build_chat_message_response(message, media_part_metadata),
        snippet=message.text_content,
    )


async def build_search_chat_message_result_list(
    messages: Iterable[ChatMessage],
    media_part_metadata: Mapping[MediaAssetId, MediaAssetPartMetadata],
) -> list[SearchChatMessageResult]:
    """Build a list of SearchChatMessageResult payloads from ChatMessage objects."""
    return [await build_search_chat_message_result(message, media_part_metadata) for message in messages]


async def build_cross_session_search_result(
    result: object,
    media_part_metadata: Mapping[MediaAssetId, MediaAssetPartMetadata],
) -> CrossSessionSearchChatMessageResult:
    """Map a domain cross-session hit without adding a second session lookup."""
    from filomesa.domain.value_objects.chat_message_search import CrossSessionChatMessageSearchResult

    if not isinstance(result, CrossSessionChatMessageSearchResult):
        raise AppException(ServerErrorCode.INTERNAL_ERROR, "Expected CrossSessionChatMessageSearchResult")
    if result.message.session_id is None:
        raise AppException(ServerErrorCode.INTERNAL_ERROR, "Cross-session search result is missing session_id")
    return CrossSessionSearchChatMessageResult(
        message=await build_chat_message_response(result.message, media_part_metadata),
        snippet=result.message.text_content,
        session_id=result.message.session_id,
        session_title=result.session_title,
    )


def build_workflow_execution_record_response(record: WorkflowExecutionRecord) -> WorkflowExecutionRecordResponse:
    """Build a WorkflowExecutionRecordResponse from a domain model."""
    return WorkflowExecutionRecordResponse.model_validate(record.model_dump())


def build_workflow_execution_step_record_response(
    record: WorkflowExecutionStepRecord,
) -> WorkflowExecutionStepRecordResponse:
    """Build a WorkflowExecutionStepRecordResponse from a domain model."""
    return WorkflowExecutionStepRecordResponse.model_validate(record.model_dump())


def build_workflow_execution_log_entry_response(
    entry: WorkflowExecutionLogEntry,
) -> WorkflowExecutionLogEntryResponse:
    """Build a WorkflowExecutionLogEntryResponse from a use-case model."""
    return WorkflowExecutionLogEntryResponse(
        execution_record=build_workflow_execution_record_response(entry.execution_record),
        step_records=[build_workflow_execution_step_record_response(record) for record in entry.step_records],
    )


def to_domain_part(part: SaveContentPartRequest) -> ContentPart:
    """Project a validated save-input part onto its domain part (media parts keep references only)."""
    if isinstance(part, SaveImagePartRequest):
        return ImagePart(
            id=part.id,
            type=part.type,
            media_type=part.media_type,
            media_asset_id=part.media_asset_id,
            quality_hint=part.quality_hint,
        )
    if isinstance(part, SaveInputAudioPartRequest):
        return InputAudioPart(
            id=part.id,
            type=part.type,
            media_asset_id=part.media_asset_id,
            media_type=part.media_type,
            format=part.format,
        )
    return part


def to_save_part_request(part: ContentPart) -> SaveContentPartRequest:
    """Project a domain part onto the save-input contract; parts the save contract rejects raise."""
    if isinstance(part, ImagePart):
        return SaveImagePartRequest(
            id=part.id,
            type=part.type,
            media_type=part.media_type,
            media_asset_id=part.media_asset_id,
            quality_hint=part.quality_hint,
        )
    if isinstance(part, InputAudioPart):
        return SaveInputAudioPartRequest(
            id=part.id,
            type=part.type,
            media_asset_id=part.media_asset_id,
            media_type=part.media_type,
            format=part.format,
        )
    if isinstance(
        part, (TextPart, TextAttachmentPart, ReasoningPart, OutputAudioPart, DecisionInputPart, DecisionOutputPart)
    ):
        return part
    raise AppException(ValidationErrorCode.FIELD_INVALID, "This part type is not accepted by the save contract")


def build_domain_messages(messages: Iterable[SaveChatMessageRequest]) -> list[ChatMessage]:
    """Convert validated save requests into domain messages carrying reference-only media parts."""
    return [
        ChatMessage(
            id=message.id,
            role=message.role,
            parts=[to_domain_part(part) for part in message.parts],
            generation_request=message.generation_request,
            generation_result=message.generation_result,
            generation_telemetry=message.generation_telemetry,
            continuation_source_message_id=message.continuation_source_message_id,
            edited_source_message_id=message.edited_source_message_id,
            parent_chat_message_id=message.parent_chat_message_id,
            created_at=message.created_at,
        )
        for message in messages
    ]
