"""Use-case level metadata handoff for message responses (reference-only media parts).

Expected values are written from the asset fixtures as fixed literals, independent of
the lookup helper under test.
"""

import uuid
from datetime import UTC, datetime

import pytest

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.entities.media_asset import MediaAsset
from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.content_part import ContentPartType, ImagePart, InputAudioPart, TextPart
from filomesa.domain.value_objects.media_asset import MediaAssetPartMetadata
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.usecase.chat.search_all_chat_messages import (
    SearchAllChatMessagesUseCase,
    SearchAllChatMessagesUseCaseRequest,
)
from filomesa.usecase.chat.search_chat_messages import SearchChatMessagesUseCase, SearchChatMessagesUseCaseRequest
from filomesa.usecase.common.media_part_metadata import load_media_part_metadata
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.export._export_temporary_chat_helpers import make_audio_asset, make_image_asset


def _media_message(
    session_id: uuid.UUID, user_id: uuid.UUID, image_asset_ids: list[uuid.UUID], audio_asset_id: uuid.UUID | None = None
) -> ChatMessage:
    parts: list[ImagePart | InputAudioPart | TextPart] = [TextPart(type=ContentPartType.TEXT, text="needle")]
    parts.extend(
        ImagePart(type=ContentPartType.IMAGE, media_type="image/png", media_asset_id=asset_id)
        for asset_id in image_asset_ids
    )
    if audio_asset_id is not None:
        parts.append(
            InputAudioPart(
                type=ContentPartType.INPUT_AUDIO,
                media_asset_id=audio_asset_id,
                media_type="audio/wav",
                format="wav",
            )
        )
    return ChatMessage(
        id=uuid.uuid4(),
        role=MessageRole.USER,
        parts=list(parts),
        session_id=session_id,
        user_id=user_id,
        created_at=datetime(2024, 1, 1, tzinfo=UTC),
    )


async def _seed(
    uow: StubUnitOfWork, *assets: MediaAsset, session_id: uuid.UUID, user_id: uuid.UUID, message: ChatMessage
) -> None:
    await uow.chat_session_command.create_session(ChatSession(id=session_id, user_id=user_id, title="s"))
    for asset in assets:
        await uow.media_asset_command.create(asset)
    await uow.chat_message_command.add_session_message(session_id, message)


@pytest.mark.asyncio
async def test_load_returns_fixed_metadata_deduplicated_in_one_query() -> None:
    user_id = uuid.uuid4()
    image, _ = make_image_asset(user_id)
    audio = make_audio_asset(user_id)
    uow = StubUnitOfWork()
    await uow.media_asset_command.create(image)
    await uow.media_asset_command.create(audio)
    first = _media_message(uuid.uuid4(), user_id, [image.id, image.id], audio.id)
    second = _media_message(uuid.uuid4(), user_id, [image.id])

    metadata = await load_media_part_metadata(uow, user_id, [first, second])

    assert metadata == {
        image.id: MediaAssetPartMetadata(filename="photo.png", original_size_bytes=8),
        audio.id: MediaAssetPartMetadata(filename="voice.wav", original_size_bytes=4),
    }
    assert uow.media_asset.part_metadata_queries == [(image.id, audio.id)]


@pytest.mark.asyncio
async def test_load_issues_no_query_for_messages_without_reference_parts() -> None:
    uow = StubUnitOfWork()
    text_only = ChatMessage(
        id=uuid.uuid4(),
        role=MessageRole.USER,
        parts=[TextPart(type=ContentPartType.TEXT, text="plain")],
    )

    assert await load_media_part_metadata(uow, uuid.uuid4(), [text_only]) == {}
    assert await load_media_part_metadata(uow, uuid.uuid4(), []) == {}
    assert uow.media_asset.part_metadata_queries == []


@pytest.mark.asyncio
async def test_load_preserves_null_asset_metadata() -> None:
    user_id = uuid.uuid4()
    image, _ = make_image_asset(user_id)
    image.original_filename = None
    image.source_size_bytes = None
    uow = StubUnitOfWork()
    await uow.media_asset_command.create(image)

    metadata = await load_media_part_metadata(uow, user_id, [_media_message(uuid.uuid4(), user_id, [image.id])])

    assert metadata == {image.id: MediaAssetPartMetadata(filename=None, original_size_bytes=None)}


@pytest.mark.asyncio
@pytest.mark.parametrize("asset_owner", ["missing", "foreign"])
async def test_load_fails_for_missing_or_foreign_assets_without_fabricating_metadata(asset_owner: str) -> None:
    user_id = uuid.uuid4()
    uow = StubUnitOfWork()
    asset_id = uuid.uuid4()
    if asset_owner == "foreign":
        foreign, _ = make_image_asset(uuid.uuid4())
        await uow.media_asset_command.create(foreign)
        asset_id = foreign.id

    with pytest.raises(AppException) as exc_info:
        await load_media_part_metadata(uow, user_id, [_media_message(uuid.uuid4(), user_id, [asset_id])])

    assert exc_info.value.error_code is ServerErrorCode.INTERNAL_ERROR


@pytest.mark.asyncio
async def test_session_search_wrapper_carries_metadata_for_returned_messages() -> None:
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    image, _ = make_image_asset(user_id)
    uow = StubUnitOfWork()
    await _seed(
        uow, image, session_id=session_id, user_id=user_id, message=_media_message(session_id, user_id, [image.id])
    )

    result = await SearchChatMessagesUseCase(uow).execute(
        SearchChatMessagesUseCaseRequest(session_id=session_id, user_id=user_id, query=["needle"])
    )

    assert result.media_part_metadata == {image.id: MediaAssetPartMetadata(filename="photo.png", original_size_bytes=8)}


@pytest.mark.asyncio
async def test_cross_session_search_wrapper_carries_metadata_for_returned_messages() -> None:
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    audio = make_audio_asset(user_id)
    uow = StubUnitOfWork()
    await _seed(
        uow, audio, session_id=session_id, user_id=user_id, message=_media_message(session_id, user_id, [], audio.id)
    )

    result = await SearchAllChatMessagesUseCase(uow).execute(
        SearchAllChatMessagesUseCaseRequest(user_id=user_id, query=["needle"])
    )

    assert result.media_part_metadata == {audio.id: MediaAssetPartMetadata(filename="voice.wav", original_size_bytes=4)}


@pytest.mark.asyncio
async def test_search_wrappers_fail_when_a_hit_references_a_missing_asset() -> None:
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    uow = StubUnitOfWork()
    await _seed(
        uow,
        session_id=session_id,
        user_id=user_id,
        message=_media_message(session_id, user_id, [uuid.uuid4()]),
    )

    with pytest.raises(AppException) as session_error:
        await SearchChatMessagesUseCase(uow).execute(
            SearchChatMessagesUseCaseRequest(session_id=session_id, user_id=user_id, query=["needle"])
        )
    with pytest.raises(AppException) as cross_session_error:
        await SearchAllChatMessagesUseCase(uow).execute(
            SearchAllChatMessagesUseCaseRequest(user_id=user_id, query=["needle"])
        )

    assert session_error.value.error_code is ServerErrorCode.INTERNAL_ERROR
    assert cross_session_error.value.error_code is ServerErrorCode.INTERNAL_ERROR
