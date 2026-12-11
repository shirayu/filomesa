"""Integration tests for SendChatMessageUseCase validation and error propagation."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from io import BytesIO
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.media_storage import BlobAttributes, ImageProperties
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.content_part import ContentPartType, ImagePart, TextPart
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.model_metadata import CapabilitySupport, ModelCapabilities
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.infrastructure.database.models import ChatSession as InfraChatSession
from filomesa.usecase.chat.send_chat_message import SendChatMessageUseCase, SendChatMessageUseCaseRequest
from tests.fakes.media_storage import FakeMediaStorage
from tests.integration.conftest import create_test_user
from tests.integration.runtime_write_test_utils import create_runtime_write_uow
from tests.unit.stubs.chat_stream_events import event_from_sse_fixture

_NEVER_YIELDS = False
"""Named false flag so a never-taken `yield` still type-checks as a live generator body."""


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


@pytest.mark.asyncio
async def test_send_chat_message_assistant_save_failure(
    db_session: AsyncSession,
    local_storage: FakeMediaStorage,
    mock_provider_registry: MagicMock,
) -> None:
    """Verify that a DB error during assistant save is propagated correctly."""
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

    uow = create_runtime_write_uow(lambda: db_session)
    commit_count = 0
    orig_commit = uow.commit

    async def mock_commit():
        nonlocal commit_count
        commit_count += 1
        if commit_count == 2:
            raise Exception("DB Error during assistant save")
        await orig_commit()

    uow.commit = mock_commit

    usecase = SendChatMessageUseCase(
        uow=uow,
        storage=local_storage,
        provider_registry=mock_provider_registry,
        media_settings=MediaSettings(),
        abort_persist_timeout_seconds=5,
    )

    request = SendChatMessageUseCaseRequest(
        session_id=session_id,
        message=ChatMessage(role=MessageRole.USER, parts=[TextPart(type=ContentPartType.TEXT, text="Hello")]),
        user_id=user_id,
        expected_revision=1,
        model_identifier=ModelIdentifier.parse("default-model"),
        params=ChatParams(),
        assistant_message_id=uuid.uuid4(),
        chat_prompt_config=None,
    )

    response = await usecase.execute(request)
    with pytest.raises(Exception) as exc_info:
        async for _ in response.completion:
            pass
    assert "DB Error during assistant save" in str(exc_info.value)


@pytest.mark.asyncio
async def test_send_chat_message_non_vision_model_raises_validation_error(
    db_session: AsyncSession,
    local_storage: FakeMediaStorage,
    mock_provider_registry: MagicMock,
) -> None:
    """Verify that sending a message with image parts to a non-vision model raises a field invalid error."""
    user_id = await create_test_user(db_session)
    session_id = uuid.uuid4()

    image_part = ImagePart(
        id=uuid.uuid4(),
        type=ContentPartType.IMAGE,
        media_type="image/jpeg",
        media_asset_id=uuid.uuid4(),
    )

    message = ChatMessage(role=MessageRole.USER, parts=[image_part])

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
        model_identifier=ModelIdentifier.parse("openai/gpt-3.5-turbo"),
        params=ChatParams(),
        assistant_message_id=uuid.uuid4(),
        capabilities=ModelCapabilities(image_input=CapabilitySupport.UNSUPPORTED),
        chat_prompt_config=None,
    )

    with pytest.raises(AppException) as exc_info:
        await usecase.execute(request)
    assert exc_info.value.error_code == "error.validation.fieldInvalid"
    assert exc_info.value.message is not None
    assert "does not support vision/image inputs" in exc_info.value.message


@pytest.mark.asyncio
async def test_send_chat_message_text_attachment_exceeding_total_limit_raises_validation_error(
    db_session: AsyncSession,
    local_storage: FakeMediaStorage,
    mock_provider_registry: MagicMock,
) -> None:
    """Verify TextAttachmentPart limits from MediaSettings are enforced at send time."""
    from filomesa.domain.value_objects.content_part import TextAttachmentPart

    user_id = await create_test_user(db_session)
    session_id = uuid.uuid4()

    attachment = TextAttachmentPart(
        id=uuid.uuid4(),
        type=ContentPartType.TEXT_ATTACHMENT,
        filename="notes.txt",
        text="way more than five bytes",
    )
    message = ChatMessage(role=MessageRole.USER, parts=[attachment])

    usecase = SendChatMessageUseCase(
        uow=create_runtime_write_uow(lambda: db_session),
        storage=local_storage,
        provider_registry=mock_provider_registry,
        media_settings=MediaSettings(message_text_max_bytes=5),
        abort_persist_timeout_seconds=5,
    )

    request = SendChatMessageUseCaseRequest(
        session_id=session_id,
        message=message,
        user_id=user_id,
        expected_revision=1,
        model_identifier=ModelIdentifier.parse("openai/gpt-3.5-turbo"),
        params=ChatParams(),
        assistant_message_id=uuid.uuid4(),
        chat_prompt_config=None,
    )

    with pytest.raises(AppException) as exc_info:
        await usecase.execute(request)
    assert exc_info.value.error_code == "error.validation.textContentTooLarge"


@pytest.mark.asyncio
async def test_send_chat_message_provider_iterator_error_is_not_reclassified(
    db_session: AsyncSession,
    local_storage: FakeMediaStorage,
) -> None:
    """Verify that a provider iterator error is not reclassified by the send use case."""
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
    message = ChatMessage(role=MessageRole.USER, parts=[image_part])

    mock_provider_registry = MagicMock()
    provider = MagicMock()

    async def mock_stream(*args: Any, **kwargs: Any):
        if _NEVER_YIELDS:
            yield event_from_sse_fixture("ignored")
        raise RuntimeError("provider rejected image input")

    provider.stream_chat_from_messages.side_effect = mock_stream
    mock_provider_registry.get.return_value = provider
    mock_provider_registry.resolve_identifier_async = AsyncMock(return_value=None)
    mock_provider_registry.resolve_async = AsyncMock(return_value=provider)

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
        model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
        params=ChatParams(),
        assistant_message_id=uuid.uuid4(),
        chat_prompt_config=None,
    )

    response = await usecase.execute(request)
    with pytest.raises(RuntimeError) as exc_info:
        async for _ in response.completion:
            pass

    assert isinstance(exc_info.value, RuntimeError)
    assert str(exc_info.value) == "provider rejected image input"


@pytest.mark.asyncio
async def test_send_chat_message_text_attachment_exceeding_message_limit_raises_validation_error(
    db_session: AsyncSession,
    local_storage: FakeMediaStorage,
    mock_provider_registry: MagicMock,
) -> None:
    from filomesa.domain.value_objects.content_part import TextAttachmentPart

    user_id = await create_test_user(db_session)
    session_id = uuid.uuid4()

    attachment = TextAttachmentPart(
        id=uuid.uuid4(),
        type=ContentPartType.TEXT_ATTACHMENT,
        filename="big.txt",
        text="abcdef",  # 6 bytes
    )
    message = ChatMessage(role=MessageRole.USER, parts=[attachment])

    usecase = SendChatMessageUseCase(
        uow=create_runtime_write_uow(lambda: db_session),
        storage=local_storage,
        provider_registry=mock_provider_registry,
        media_settings=MediaSettings(message_text_max_bytes=5),
        abort_persist_timeout_seconds=5,
    )

    request = SendChatMessageUseCaseRequest(
        session_id=session_id,
        message=message,
        user_id=user_id,
        expected_revision=1,
        model_identifier=ModelIdentifier.parse("openai/gpt-3.5-turbo"),
        params=ChatParams(),
        assistant_message_id=uuid.uuid4(),
        chat_prompt_config=None,
    )

    with pytest.raises(AppException) as exc_info:
        await usecase.execute(request)
    assert exc_info.value.error_code == "error.validation.textContentTooLarge"
    assert exc_info.value.message is not None
    assert "Message text size of 6 bytes exceeds the 5 byte limit" in exc_info.value.message
