"""Tests for presentation mappers."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest

from filomesa.domain.entities.api_key import ApiKey
from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_message_search import CrossSessionChatMessageSearchResult
from filomesa.domain.value_objects.content_part import (
    ContentPartType,
    ImagePart,
    InputAudioPart,
    TextAttachmentPart,
    TextPart,
)
from filomesa.domain.value_objects.content_part_operations import extract_search_text
from filomesa.domain.value_objects.identifiers import MediaAssetId
from filomesa.domain.value_objects.media_asset import MediaAssetPartMetadata
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.presentation.mappers import (
    build_api_key_info_list,
    build_chat_message_response,
    build_chat_message_response_list,
    build_cross_session_search_result,
    build_search_chat_message_result,
    build_search_chat_message_result_list,
)

_CONTENT_PREFIX = "/api/media/assets/"


@pytest.mark.asyncio
async def test_build_chat_message_response_rejects_message_without_id() -> None:
    message = ChatMessage(
        id=None,
        role=MessageRole.USER,
        parts=[TextPart(type=ContentPartType.TEXT, text="unsaved")],
        session_id=None,
        user_id=None,
    )

    with pytest.raises(AppException) as exc_info:
        await build_chat_message_response(message, {})

    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR


@pytest.fixture
def sample_api_key() -> ApiKey:
    return ApiKey(
        id=uuid.uuid4(),
        name="Test Key",
        scope=UserRole.USER,
        is_active=True,
        last_used_at=None,
        expires_at=None,
        created_at=datetime.now(UTC),
        created_by=uuid.uuid4(),
    )


def test_build_api_key_info_list_with_tuples(sample_api_key: ApiKey) -> None:
    result = build_api_key_info_list([(sample_api_key, "testuser")])
    assert len(result) == 1
    assert result[0].id == sample_api_key.id
    assert result[0].name == "Test Key"
    assert result[0].created_by_username == "testuser"


def test_build_api_key_info_list_with_plain_api_keys(sample_api_key: ApiKey) -> None:
    result = build_api_key_info_list([sample_api_key])
    assert len(result) == 1
    assert result[0].id == sample_api_key.id
    assert result[0].created_by_username is None


def test_build_api_key_info_list_with_mixed_inputs(sample_api_key: ApiKey) -> None:

    second_key = ApiKey(
        id=uuid.uuid4(),
        name="Second Key",
        scope=UserRole.ADMIN,
        is_active=True,
        last_used_at=None,
        expires_at=None,
        created_at=datetime.now(UTC),
        created_by=uuid.uuid4(),
    )

    result = [
        *build_api_key_info_list([(sample_api_key, "user1")]),
        *build_api_key_info_list([second_key]),
        *build_api_key_info_list([(second_key, None)]),
    ]

    assert len(result) == 3
    assert result[0].created_by_username == "user1"
    assert result[1].created_by_username is None
    assert result[2].created_by_username is None


@pytest.mark.asyncio
async def test_build_chat_message_response_adds_download_image_urls() -> None:
    user_id = uuid.uuid4()
    message_id = uuid.uuid4()
    media_asset_id = uuid.uuid4()
    image_part = ImagePart(
        type=ContentPartType.IMAGE,
        media_type="image/jpeg",
        media_asset_id=media_asset_id,
    )
    message = ChatMessage(
        id=message_id,
        role=MessageRole.USER,
        parts=[image_part],
        session_id=uuid.uuid4(),
        user_id=user_id,
    )

    response = await build_chat_message_response(
        message,
        {media_asset_id: MediaAssetPartMetadata(filename="photo.jpg", original_size_bytes=1234)},
    )

    dumped_part = response.parts[0].model_dump()
    base = _CONTENT_PREFIX + str(media_asset_id) + "/content?representation="
    assert dumped_part["display_url"] == base + "display"
    assert dumped_part["full_url"] == base + "full"
    assert dumped_part["download_url"] == base + "download"
    assert dumped_part["filename"] == "photo.jpg"
    assert dumped_part["original_size_bytes"] == 1234


@pytest.mark.asyncio
async def test_build_chat_message_response_adds_audio_representation_urls() -> None:
    media_asset_id = uuid.uuid4()
    message = ChatMessage(
        id=uuid.uuid4(),
        role=MessageRole.USER,
        parts=[
            InputAudioPart(
                type=ContentPartType.INPUT_AUDIO,
                media_asset_id=media_asset_id,
                media_type="audio/wav",
                format="wav",
            )
        ],
        session_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
    )

    response = await build_chat_message_response(
        message,
        {media_asset_id: MediaAssetPartMetadata(filename="speech.wav", original_size_bytes=None)},
    )

    assert response.model_dump(mode="json")["parts"][0] == {
        "id": str(message.parts[0].id),
        "type": "input_audio",
        "media_asset_id": str(media_asset_id),
        "media_type": "audio/wav",
        "format": "wav",
        "filename": "speech.wav",
        "original_size_bytes": None,
        "display_url": f"/api/media/assets/{media_asset_id}/content?representation=display",
        "full_url": f"/api/media/assets/{media_asset_id}/content?representation=full",
        "download_url": f"/api/media/assets/{media_asset_id}/content?representation=download",
        "export_relative_path": None,
    }


@pytest.mark.asyncio
async def test_build_chat_message_response_preserves_text_attachment_part() -> None:
    """TextAttachmentPart must discriminate correctly through ContentPartResponse, not fall back to UnknownPart."""
    message = ChatMessage(
        id=uuid.uuid4(),
        role=MessageRole.USER,
        parts=[
            TextAttachmentPart(
                type=ContentPartType.TEXT_ATTACHMENT,
                filename="notes.md",
                text="hello world",
            )
        ],
        session_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
    )

    response = await build_chat_message_response(message, {})

    part = response.parts[0]
    assert isinstance(part, TextAttachmentPart)
    assert part.filename == "notes.md"
    assert part.text == "hello world"


@pytest.mark.asyncio
async def test_build_search_chat_message_result_snippet_matches_extract_search_text() -> None:
    message = ChatMessage(
        id=uuid.uuid4(),
        role=MessageRole.USER,
        parts=[
            TextPart(type=ContentPartType.TEXT, text="visible body"),
            TextAttachmentPart(
                type=ContentPartType.TEXT_ATTACHMENT,
                filename="notes.txt",
                text="attached-only content",
            ),
        ],
        session_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
    )

    result = await build_search_chat_message_result(message, {})

    assert result.snippet == extract_search_text(message.parts)
    assert result.message.parts == message.parts


@pytest.mark.asyncio
async def test_build_search_chat_message_result_list_pairs_each_message() -> None:
    messages = [
        ChatMessage(
            id=uuid.uuid4(),
            role=MessageRole.USER,
            parts=[TextPart(type=ContentPartType.TEXT, text=f"message {index}")],
            session_id=uuid.uuid4(),
            user_id=uuid.uuid4(),
        )
        for index in range(3)
    ]

    results = await build_search_chat_message_result_list(messages, {})

    assert len(results) == 3
    assert [result.snippet for result in results] == [extract_search_text(m.parts) for m in messages]


@pytest.mark.asyncio
async def test_build_chat_message_response_list_returns_download_urls() -> None:
    user_id = uuid.uuid4()
    messages: list[ChatMessage] = []
    metadata: dict[MediaAssetId, MediaAssetPartMetadata] = {}
    for _ in range(5):
        message_id = uuid.uuid4()
        media_asset_id = uuid.uuid4()
        image_part = ImagePart(
            type=ContentPartType.IMAGE,
            media_type="image/jpeg",
            media_asset_id=media_asset_id,
        )
        metadata[media_asset_id] = MediaAssetPartMetadata(filename=None, original_size_bytes=None)
        messages.append(
            ChatMessage(
                id=message_id,
                role=MessageRole.USER,
                parts=[image_part],
                session_id=uuid.uuid4(),
                user_id=user_id,
            )
        )

    responses = await build_chat_message_response_list(messages, metadata)

    assert len(responses) == len(messages)
    for resp in responses:
        dumped = resp.parts[0].model_dump()
        assert dumped["display_url"].startswith(_CONTENT_PREFIX)
        assert dumped["full_url"].endswith("representation=full")


@pytest.mark.asyncio
async def test_build_cross_session_search_result_carries_the_owning_session() -> None:
    """The cross-session hit already knows its session, so no second lookup is needed."""
    session_id = uuid.uuid4()
    message = ChatMessage(
        id=uuid.uuid4(),
        role=MessageRole.USER,
        parts=[TextPart(type=ContentPartType.TEXT, text="needle in this session")],
        session_id=session_id,
        user_id=uuid.uuid4(),
    )
    hit = CrossSessionChatMessageSearchResult(message=message, session_title="Planning notes")

    result = await build_cross_session_search_result(hit, {})

    assert result.session_id == session_id
    assert result.session_title == "Planning notes"
    assert result.snippet == extract_search_text(message.parts)
    assert result.message.parts == message.parts


@pytest.mark.asyncio
async def test_build_cross_session_search_result_preserves_an_absent_session_title() -> None:
    message = ChatMessage(
        id=uuid.uuid4(),
        role=MessageRole.ASSISTANT,
        parts=[TextPart(type=ContentPartType.TEXT, text="untitled session hit")],
        session_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
    )
    hit = CrossSessionChatMessageSearchResult(message=message, session_title=None)

    result = await build_cross_session_search_result(hit, {})

    assert result.session_title is None


@pytest.mark.asyncio
async def test_build_cross_session_search_result_rejects_a_foreign_result_type() -> None:
    with pytest.raises(AppException) as exc_info:
        await build_cross_session_search_result(object(), {})

    assert exc_info.value.error_code is ServerErrorCode.INTERNAL_ERROR


@pytest.mark.asyncio
async def test_build_cross_session_search_result_rejects_a_hit_without_a_session() -> None:
    """A cross-session response cannot be built without the session it points at."""
    message = ChatMessage(
        id=uuid.uuid4(),
        role=MessageRole.USER,
        parts=[TextPart(type=ContentPartType.TEXT, text="orphaned hit")],
        session_id=None,
        user_id=uuid.uuid4(),
    )
    hit = CrossSessionChatMessageSearchResult(message=message, session_title=None)

    with pytest.raises(AppException) as exc_info:
        await build_cross_session_search_result(hit, {})

    assert exc_info.value.error_code is ServerErrorCode.INTERNAL_ERROR
    assert "session_id" in (exc_info.value.message or "")


@pytest.mark.asyncio
async def test_build_chat_message_response_rejects_media_part_without_asset_metadata() -> None:
    media_asset_id = uuid.uuid4()
    message = ChatMessage(
        id=uuid.uuid4(),
        role=MessageRole.USER,
        parts=[ImagePart(type=ContentPartType.IMAGE, media_type="image/jpeg", media_asset_id=media_asset_id)],
        session_id=uuid.uuid4(),
        user_id=uuid.uuid4(),
    )

    with pytest.raises(AppException) as exc_info:
        await build_chat_message_response(message, {})

    assert exc_info.value.error_code is ServerErrorCode.INTERNAL_ERROR
