"""Integration tests for SendChatMessageUseCase provider payload generation."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from io import BytesIO
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.services.media_storage import BlobAttributes, ImageProperties
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.content_part import ContentPartType, ImagePart, TextPart
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.infrastructure.database.models import ChatSession as InfraChatSession
from filomesa.usecase.chat.send_chat_message import SendChatMessageUseCase, SendChatMessageUseCaseRequest
from tests.factories import validate_json_array
from tests.fakes.media_storage import FakeMediaStorage
from tests.integration.conftest import create_test_user
from tests.integration.runtime_write_test_utils import create_runtime_write_uow
from tests.unit.stubs.chat_stream_events import event_from_sse_fixture


@pytest.fixture
def local_storage() -> FakeMediaStorage:
    """Provide an isolated media storage fake."""
    return FakeMediaStorage()


@pytest.fixture
def mock_provider_registry() -> MagicMock:
    """Fixture providing a mocked ProviderRegistry."""
    registry = MagicMock()
    provider = MagicMock()

    async def mock_stream(*args: Any, **kwargs: Any):
        yield event_from_sse_fixture("Hello")
        yield event_from_sse_fixture(" world")

    provider.stream_chat_from_messages.side_effect = mock_stream
    registry.get.return_value = provider
    registry.resolve_identifier_async = AsyncMock(return_value=None)
    registry.resolve_async = AsyncMock(return_value=provider)
    return registry


async def _arrange_test_media_asset(
    db_session: AsyncSession,
    user_id: uuid.UUID,
    asset_id: uuid.UUID,
) -> None:
    from filomesa.domain.value_objects.media_asset import (
        MediaAssetState,
        MediaProcessingSource,
        MediaPurpose,
        MediaSource,
        MediaVariantKind,
    )
    from filomesa.infrastructure.database.media_models import MediaAssetModel, MediaVariantModel

    asset = MediaAssetModel(
        id=asset_id,
        owner_user_id=user_id,
        source=MediaSource.UPLOAD,
        purpose=MediaPurpose.VISION,
        processing_source=MediaProcessingSource.RAW,
        state=MediaAssetState.TEMPORARY,
        expires_at=datetime.now(UTC) + timedelta(minutes=15),
    )
    db_session.add(asset)

    variant = MediaVariantModel(
        media_asset_id=asset_id,
        purpose=MediaPurpose.VISION,
        kind=MediaVariantKind.ORIGINAL,
        storage_key=f"media/{user_id}/pending/vision/{asset_id}/original.jpg",
        content_type="image/jpeg",
        size_bytes=1024,
        image_properties={"width": 100, "height": 100},
    )
    db_session.add(variant)
    await db_session.commit()


@pytest.mark.asyncio
async def test_send_chat_message_default_provider(
    db_session: AsyncSession,
    local_storage: FakeMediaStorage,
    mock_provider_registry: MagicMock,
) -> None:
    """Verify that an unqualified model resolves through the default provider."""
    user_id = await create_test_user(db_session)
    session_id = uuid.uuid4()

    session = InfraChatSession(
        id=session_id,
        user_id=user_id,
        title="Test Session",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
    )
    db_session.add(session)
    await db_session.commit()

    message = ChatMessage(
        role=MessageRole.USER,
        parts=[],
    )

    usecase = SendChatMessageUseCase(
        uow=create_runtime_write_uow(lambda: db_session),
        storage=local_storage,
        provider_registry=mock_provider_registry,
        media_settings=MediaSettings(),
        abort_persist_timeout_seconds=5,
    )

    request = SendChatMessageUseCaseRequest(
        session_id=session_id,
        message=message,
        user_id=user_id,
        expected_revision=1,
        model_identifier=ModelIdentifier.parse("some-model"),
        params=ChatParams(),
        assistant_message_id=uuid.uuid4(),
        chat_prompt_config=None,
    )

    response = await usecase.execute(request)
    # Drain generator to verify completion
    async for _ in response.completion:
        pass

    mock_provider_registry.resolve_async.assert_awaited_once_with(ModelIdentifier.parse("some-model"))


@pytest.mark.asyncio
async def test_send_chat_message_with_text_attachment_openai_compatible_payload(
    db_session: AsyncSession,
    local_storage: FakeMediaStorage,
) -> None:
    """Verify OpenAICompatibleProvider correctly formats TextAttachmentPart in api_payload."""
    from filomesa.domain.value_objects.content_part import TextAttachmentPart
    from filomesa.infrastructure.providers.openai_compatible import OpenAICompatibleProvider

    user_id = await create_test_user(db_session)
    session_id = uuid.uuid4()

    session = InfraChatSession(
        id=session_id,
        user_id=user_id,
        title="Test Session",
        created_at=datetime.now(UTC),
        last_activity=datetime.now(UTC),
    )
    db_session.add(session)
    await db_session.commit()

    attachment = TextAttachmentPart(
        id=uuid.uuid4(),
        type=ContentPartType.TEXT_ATTACHMENT,
        filename="notes.txt",
        text="Hello Attachment World",
    )

    # Case 1: Without image. Expected: message.content is a combined string of parts' texts.
    message_without_image = ChatMessage(
        role=MessageRole.USER,
        parts=[TextPart(type=ContentPartType.TEXT, text="User message"), attachment],
    )

    # Mock streaming handler
    mock_streaming_handler = MagicMock()

    async def mock_stream(*args: Any, **kwargs: Any):
        yield event_from_sse_fixture("Response text")

    mock_streaming_handler.stream_chat = MagicMock(side_effect=mock_stream)

    # Instantiate real provider with mock streaming handler and client
    mock_client = AsyncMock()
    provider = OpenAICompatibleProvider(
        openai_client=mock_client,
        storage=local_storage,
    )
    provider._streaming_handler = mock_streaming_handler

    # Set up registry to return this provider
    mock_provider_registry = MagicMock()
    mock_provider_registry.resolve_identifier_async = AsyncMock(return_value=None)
    mock_provider_registry.resolve_async = AsyncMock(return_value=provider)

    usecase = SendChatMessageUseCase(
        uow=create_runtime_write_uow(lambda: db_session),
        storage=local_storage,
        provider_registry=mock_provider_registry,
        media_settings=MediaSettings(),
        abort_persist_timeout_seconds=5,
    )

    request_without_image = SendChatMessageUseCaseRequest(
        session_id=session_id,
        message=message_without_image,
        user_id=user_id,
        expected_revision=1,
        model_identifier=ModelIdentifier.parse("openai/gpt-4"),
        params=ChatParams(),
        assistant_message_id=uuid.uuid4(),
        chat_prompt_config=None,
    )

    response = await usecase.execute(request_without_image)
    async for _ in response.completion:
        pass

    assert mock_streaming_handler.stream_chat.call_count == 1
    api_payload = mock_streaming_handler.stream_chat.call_args[0][1]
    messages = api_payload.get("messages", [])
    assert len(messages) > 0
    user_msg_payload = messages[-1]
    assert user_msg_payload["role"] == "user"
    assert user_msg_payload["content"] == "User message Hello Attachment World"

    # Case 2: With image. Expected: message.content is a list of structured content parts including TextAttachmentPart.
    mock_streaming_handler.stream_chat.reset_mock()

    asset_id = uuid.uuid4()
    await _arrange_test_media_asset(db_session, user_id, asset_id)
    await local_storage.put(
        MediaObjectKey(f"media/{user_id}/pending/vision/{asset_id}/original.jpg"),
        BytesIO(b"image"),
        "image/jpeg",
        attributes=BlobAttributes(original_filename="image.jpg"),
        image_properties=ImageProperties(width=100, height=100),
    )

    image_part = ImagePart(
        id=uuid.uuid4(),
        type=ContentPartType.IMAGE,
        media_type="image/jpeg",
        media_asset_id=asset_id,
    )

    message_with_image = ChatMessage(
        role=MessageRole.USER,
        parts=[TextPart(type=ContentPartType.TEXT, text="User message"), attachment, image_part],
    )

    request_with_image = SendChatMessageUseCaseRequest(
        session_id=session_id,
        message=message_with_image,
        user_id=user_id,
        expected_revision=3,
        model_identifier=ModelIdentifier.parse("openai/gpt-4"),
        params=ChatParams(),
        assistant_message_id=uuid.uuid4(),
        chat_prompt_config=None,
    )

    response = await usecase.execute(request_with_image)
    async for _ in response.completion:
        pass

    assert mock_streaming_handler.stream_chat.call_count == 1
    api_payload = mock_streaming_handler.stream_chat.call_args[0][1]
    messages = api_payload.get("messages", [])
    assert len(messages) > 0
    user_msg_payload = messages[-1]
    assert user_msg_payload["role"] == "user"
    content = user_msg_payload["content"]
    content_list = validate_json_array(content)
    assert len(content_list) == 3
    assert content_list[0] == {"type": "text", "text": "User message"}
    assert content_list[1] == {"type": "text", "text": "notes.txt:\nHello Attachment World"}
    assert content_list[2]["type"] == "image_url"
