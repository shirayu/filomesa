"""Tests for SendChatMessageUseCase media asset resolution in history."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.entities.media_asset import MediaAsset
from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.llm_provider import LLMProviderInterface
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.services.provider_registry import ProviderRegistryInterface
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.content_part import ContentPartType, ImagePart, InputAudioPart
from filomesa.domain.value_objects.media_asset import MediaPurpose, MediaVariantKind
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.provider_message import ProviderAudioPart, ProviderImagePart, ProviderMessage
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.usecase.chat.send_chat_message import SendChatMessageUseCase, SendChatMessageUseCaseRequest
from tests.unit.stubs.chat_stream_events import event_from_sse_fixture
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.chat.conftest import make_session as _make_session


@pytest.mark.asyncio
async def test_send_chat_message_resolves_image_part_media_variant_in_history() -> None:
    """History messages containing an ImagePart must have their media content resolved."""
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    asset_id = uuid.uuid4()
    storage_key = MediaObjectKey.parse(f"media/{user_id}/{asset_id}/original.jpg")

    storage = AsyncMock(spec=MediaStorageInterface)
    storage.get.return_value = b"image-bytes"
    uow = StubUnitOfWork()

    uow.media_asset.assets[asset_id] = MediaAsset.model_construct(
        owner_user_id=user_id,
        purpose=MediaPurpose.VISION,
        variants=[
            SimpleNamespace(
                kind=MediaVariantKind.ORIGINAL,
                storage_key=storage_key,
                content_type="image/jpeg",
            )
        ],
    )

    provider = MagicMock(spec=LLMProviderInterface)
    called_messages: list[ProviderMessage] = []

    async def dummy_stream(messages: list[ProviderMessage], *a: Any, **kw: Any):
        nonlocal called_messages
        called_messages = messages
        yield event_from_sse_fixture("response chunk")

    provider.stream_chat_from_messages.side_effect = dummy_stream

    registry = MagicMock(spec=ProviderRegistryInterface)
    registry.get.return_value = provider
    registry.resolve_async.return_value = provider

    user_message = ChatMessage(
        id=uuid.uuid4(),
        role=MessageRole.USER,
        parts=[
            ImagePart(
                type=ContentPartType.IMAGE,
                media_type="image/jpeg",
                media_asset_id=asset_id,
            )
        ],
        parent_chat_message_id=None,
        created_at=datetime.now(UTC),
    )

    usecase = SendChatMessageUseCase(
        uow=uow,
        storage=storage,
        provider_registry=registry,
        media_settings=MediaSettings(),
        abort_persist_timeout_seconds=5,
    )

    await uow.chat_session_command.create_session(_make_session(session_id, user_id))

    request = SendChatMessageUseCaseRequest(
        session_id=session_id,
        message=user_message,
        user_id=user_id,
        expected_revision=1,
        model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
        params=ChatParams(),
        assistant_message_id=uuid.uuid4(),
        chat_prompt_config=None,
    )

    response = await usecase.execute(request)
    async for _ in response.completion:
        pass

    assert len(called_messages) == 1
    assert called_messages[0].parts == [ProviderImagePart(data=b"image-bytes", content_type="image/jpeg")]


@pytest.mark.asyncio
async def test_send_chat_message_rejects_missing_media_asset_before_provider_call() -> None:
    """History ImageParts referencing a missing asset fail conversion instead of reaching the provider."""
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    asset_id = uuid.uuid4()

    storage = AsyncMock(spec=MediaStorageInterface)
    uow = StubUnitOfWork()

    provider = MagicMock(spec=LLMProviderInterface)
    called_messages: list[ProviderMessage] = []

    async def dummy_stream(messages: list[ProviderMessage], *a: Any, **kw: Any):
        nonlocal called_messages
        called_messages = messages
        yield event_from_sse_fixture("response chunk")

    provider.stream_chat_from_messages.side_effect = dummy_stream
    registry = MagicMock(spec=ProviderRegistryInterface)
    registry.get.return_value = provider
    registry.resolve_async.return_value = provider

    user_message = ChatMessage(
        id=uuid.uuid4(),
        role=MessageRole.USER,
        parts=[
            ImagePart(
                type=ContentPartType.IMAGE,
                media_type="image/jpeg",
                media_asset_id=asset_id,
            )
        ],
        parent_chat_message_id=None,
        created_at=datetime.now(UTC),
    )

    usecase = SendChatMessageUseCase(
        uow=uow,
        storage=storage,
        provider_registry=registry,
        media_settings=MediaSettings(),
        abort_persist_timeout_seconds=5,
    )

    await uow.chat_session_command.create_session(_make_session(session_id, user_id))

    request = SendChatMessageUseCaseRequest(
        session_id=session_id,
        message=user_message,
        user_id=user_id,
        expected_revision=1,
        model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
        params=ChatParams(),
        assistant_message_id=uuid.uuid4(),
        chat_prompt_config=None,
    )

    with pytest.raises(AppException) as exc_info:
        await usecase.execute(request)

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID
    provider.stream_chat_from_messages.assert_not_called()
    storage.get.assert_not_called()


@pytest.mark.asyncio
async def test_send_chat_message_resolves_input_audio_original_variant_in_history() -> None:
    """Input audio uses the original download representation for provider bytes."""
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    asset_id = uuid.uuid4()
    storage_key = MediaObjectKey.parse(f"media/{user_id}/{asset_id}/original.wav")

    storage = AsyncMock(spec=MediaStorageInterface)
    storage.get.return_value = b"audio-bytes"
    uow = StubUnitOfWork()
    uow.media_asset.assets[asset_id] = MediaAsset.model_construct(
        owner_user_id=user_id,
        purpose=MediaPurpose.AUDIO,
        variants=[
            SimpleNamespace(
                kind=MediaVariantKind.ORIGINAL,
                storage_key=storage_key,
                content_type="audio/wav",
            )
        ],
    )

    provider = MagicMock(spec=LLMProviderInterface)
    called_messages: list[ProviderMessage] = []

    async def dummy_stream(messages: list[ProviderMessage], *a: Any, **kw: Any):
        nonlocal called_messages
        called_messages = messages
        yield event_from_sse_fixture("response chunk")

    provider.stream_chat_from_messages.side_effect = dummy_stream
    registry = MagicMock(spec=ProviderRegistryInterface)
    registry.resolve_async.return_value = provider

    user_message = ChatMessage(
        id=uuid.uuid4(),
        role=MessageRole.USER,
        parts=[
            InputAudioPart(
                type=ContentPartType.INPUT_AUDIO,
                media_asset_id=asset_id,
                media_type="audio/wav",
                format="wav",
            )
        ],
        parent_chat_message_id=None,
        created_at=datetime.now(UTC),
    )
    usecase = SendChatMessageUseCase(
        uow=uow,
        storage=storage,
        provider_registry=registry,
        media_settings=MediaSettings(),
        abort_persist_timeout_seconds=5,
    )
    await uow.chat_session_command.create_session(_make_session(session_id, user_id))

    response = await usecase.execute(
        SendChatMessageUseCaseRequest(
            session_id=session_id,
            message=user_message,
            user_id=user_id,
            expected_revision=1,
            model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
            params=ChatParams(),
            assistant_message_id=uuid.uuid4(),
            chat_prompt_config=None,
        )
    )
    async for _ in response.completion:
        pass

    assert called_messages[0].parts == [ProviderAudioPart(data=b"audio-bytes", content_type="audio/wav")]
