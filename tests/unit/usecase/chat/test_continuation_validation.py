"""Tests for assistant continuation validation helpers."""

from __future__ import annotations

import uuid

import pytest

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ChatErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.content_part import ContentPartType, InputAudioPart
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.model_metadata import CapabilitySupport, ModelCapabilities
from filomesa.usecase.chat.continuation_validation import (
    validate_assistant_message_id_available,
    validate_audio_input_support,
)
from filomesa.usecase.chat.continue_assistant_message_contract import ContinueAssistantMessageUseCaseRequest
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.chat.continue_assistant_message_helpers import make_session, text_message


def test_validate_audio_input_support_rejects_unsupported_model() -> None:
    message = ChatMessage(
        role=MessageRole.USER,
        parts=[
            InputAudioPart(
                type=ContentPartType.INPUT_AUDIO,
                media_asset_id=uuid.uuid4(),
                media_type="audio/wav",
                format="wav",
            )
        ],
    )

    with pytest.raises(AppException, match="does not support audio inputs") as exc_info:
        validate_audio_input_support(
            [message],
            ModelCapabilities(audio_input=CapabilitySupport.UNSUPPORTED),
            ModelIdentifier.parse("openai/gpt-4o").to_wire_value(),
        )

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


def test_validate_audio_input_support_rejects_ogg_provider_format() -> None:
    message = ChatMessage(
        role=MessageRole.USER,
        parts=[
            InputAudioPart(
                type=ContentPartType.INPUT_AUDIO,
                media_asset_id=uuid.uuid4(),
                media_type="audio/ogg",
                format="ogg",
            )
        ],
    )

    with pytest.raises(AppException, match="cannot be sent") as exc_info:
        validate_audio_input_support(
            [message],
            ModelCapabilities(audio_input=CapabilitySupport.SUPPORTED),
            ModelIdentifier.parse("openai/gpt-4o").to_wire_value(),
        )

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


@pytest.mark.asyncio
async def test_validate_assistant_message_id_available_rejects_existing_id() -> None:
    uow = StubUnitOfWork()
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    assistant_message_id = uuid.uuid4()
    source_message_id = uuid.uuid4()
    await uow.chat_session_command.create_session(make_session(session_id, user_id))
    await uow.chat_message_command.add_session_message(
        session_id,
        text_message(
            message_id=assistant_message_id,
            session_id=session_id,
            user_id=user_id,
            role=MessageRole.ASSISTANT,
            text="already saved",
            parent_id=source_message_id,
        ),
    )

    with pytest.raises(AppException) as exc_info:
        await validate_assistant_message_id_available(
            uow,
            ContinueAssistantMessageUseCaseRequest(
                session_id=session_id,
                source_message_id=source_message_id,
                user_id=user_id,
                expected_revision=1,
                model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
                params=ChatParams(),
                assistant_message_id=assistant_message_id,
                chat_prompt_config=None,
            ),
        )

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


@pytest.mark.asyncio
async def test_validate_assistant_message_id_available_rejects_id_owned_by_another_session() -> None:
    """Continuation assistant IDs are globally reserved, not only unique per session."""
    uow = StubUnitOfWork()
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    other_session_id = uuid.uuid4()
    assistant_message_id = uuid.uuid4()
    source_message_id = uuid.uuid4()
    await uow.chat_session_command.create_session(make_session(session_id, user_id))
    await uow.chat_session_command.create_session(make_session(other_session_id, user_id))
    await uow.chat_message_command.add_session_message(
        other_session_id,
        text_message(
            message_id=assistant_message_id,
            session_id=other_session_id,
            user_id=user_id,
            role=MessageRole.ASSISTANT,
            text="already saved elsewhere",
            parent_id=source_message_id,
        ),
    )

    with pytest.raises(AppException) as exc_info:
        await validate_assistant_message_id_available(
            uow,
            ContinueAssistantMessageUseCaseRequest(
                session_id=session_id,
                source_message_id=source_message_id,
                user_id=user_id,
                expected_revision=1,
                model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
                params=ChatParams(),
                assistant_message_id=assistant_message_id,
                chat_prompt_config=None,
            ),
            allow_existing_in_session=True,
        )

    assert exc_info.value.error_code == ChatErrorCode.MESSAGE_NOT_FOUND


@pytest.mark.asyncio
async def test_validate_assistant_message_id_available_returns_same_session_retry_candidate() -> None:
    uow = StubUnitOfWork()
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    assistant_message_id = uuid.uuid4()
    source_message_id = uuid.uuid4()
    await uow.chat_session_command.create_session(make_session(session_id, user_id))
    expected_message = await uow.chat_message_command.add_session_message(
        session_id,
        text_message(
            message_id=assistant_message_id,
            session_id=session_id,
            user_id=user_id,
            role=MessageRole.ASSISTANT,
            text="already saved",
            parent_id=source_message_id,
        ),
    )

    existing_message = await validate_assistant_message_id_available(
        uow,
        ContinueAssistantMessageUseCaseRequest(
            session_id=session_id,
            source_message_id=source_message_id,
            user_id=user_id,
            expected_revision=1,
            model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
            params=ChatParams(),
            assistant_message_id=assistant_message_id,
            chat_prompt_config=None,
        ),
        allow_existing_in_session=True,
    )

    assert existing_message == expected_message
