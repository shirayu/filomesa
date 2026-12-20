"""Validation helpers for assistant continuation use case."""

from __future__ import annotations

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ChatErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.content_part import ImagePart, InputAudioPart
from filomesa.domain.value_objects.identifiers import WireModelId
from filomesa.domain.value_objects.media_constraints import audio_provider_format
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.model_metadata import CapabilitySupport, ModelCapabilities
from filomesa.usecase.chat.continue_assistant_message_contract import ContinueAssistantMessageUseCaseRequest
from filomesa.usecase.common.chat import get_existing_message_in_session


def validate_source_message(
    source_message: ChatMessage | None,
    request: ContinueAssistantMessageUseCaseRequest,
) -> None:
    if source_message is None:
        raise AppException(ChatErrorCode.MESSAGE_NOT_FOUND, "Source assistant message not found")
    if source_message.session_id != request.session_id or source_message.user_id != request.user_id:
        raise AppException(ChatErrorCode.MESSAGE_NOT_FOUND, "Source assistant message not found")
    if source_message.role != MessageRole.ASSISTANT:
        raise AppException(ValidationErrorCode.FIELD_INVALID, "Only assistant messages can be continued")


def validate_not_structured_output(params: ChatParams, source_message: ChatMessage | None) -> None:
    """Reject continuation under or of structured output; grammar constraints cannot resume mid-document."""
    source_request = source_message.generation_request if source_message is not None else None
    source_params = source_request.chat_params if source_request is not None else None
    if params.has_structured_output or (source_params is not None and source_params.has_structured_output):
        raise AppException(
            ValidationErrorCode.FIELD_INVALID,
            "Continuation is not supported with structured output (response_format json_object or json_schema)",
        )


async def validate_assistant_message_id_available(
    uow: UnitOfWorkInterface,
    request: ContinueAssistantMessageUseCaseRequest,
    *,
    allow_existing_in_session: bool = False,
) -> ChatMessage | None:
    existing_message = await get_existing_message_in_session(uow, request.assistant_message_id, request.session_id)
    if existing_message is None:
        return None
    if allow_existing_in_session:
        return existing_message
    raise AppException(
        ValidationErrorCode.FIELD_INVALID,
        "assistant_message_id is already used in this session.",
    )


def validate_vision_support(
    messages: list[ChatMessage],
    capabilities: ModelCapabilities,
    model_reference: WireModelId,
) -> bool:
    has_images = any(isinstance(part, ImagePart) for message in messages for part in message.parts)
    if has_images and capabilities.image_input == CapabilitySupport.UNSUPPORTED:
        raise AppException(
            ValidationErrorCode.FIELD_INVALID,
            f"Model '{model_reference}' does not support vision/image inputs.",
        )
    return has_images


def validate_audio_input_support(
    messages: list[ChatMessage],
    capabilities: ModelCapabilities,
    model_reference: WireModelId,
) -> bool:
    """Validate audio parts against model capability and provider format support."""
    audio_parts = [part for message in messages for part in message.parts if isinstance(part, InputAudioPart)]
    if not audio_parts:
        return False
    if capabilities.audio_input == CapabilitySupport.UNSUPPORTED:
        raise AppException(
            ValidationErrorCode.FIELD_INVALID,
            f"Model '{model_reference}' does not support audio inputs.",
        )
    for part in audio_parts:
        audio_provider_format(part.media_type)
    return True
