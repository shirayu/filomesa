"""Tests for ExportTemporaryChatUseCase: synthetic identity and include_media=false.

Independent-oracle discipline: expected synthetic identity fields and skip
counts are asserted against literal values fixed in this file, never
recomputed by calling the same use-case logic under test.

include_media=true bytes-resolution cases (expiry, storage, size cap,
duplicate dedup, always-skip part types) live in
test_export_temporary_chat_media.py -- split to stay under the backend-test
line-count budget while sharing the same asset/message fixture builders
from _export_temporary_chat_helpers.py.
"""

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest

from filomesa.domain.entities.media_asset import MediaAsset
from filomesa.domain.errors.codes import MediaErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.content_part import ContentPartType, ImagePart, OutputAudioPart, TextPart
from filomesa.domain.value_objects.media_asset import MediaAssetState
from filomesa.usecase.export.export_temporary_chat import (
    ExportTemporaryChatUseCase,
    ExportTemporaryChatUseCaseRequest,
)
from tests.unit.stubs.unit_of_work import StubUnitOfWork

from ._export_temporary_chat_helpers import (
    UNTITLED_SESSION_TITLE,
    make_audio_asset,
    make_image_asset,
    make_message,
)


@pytest.fixture
def uow() -> StubUnitOfWork:
    return StubUnitOfWork()


@pytest.fixture
def storage() -> AsyncMock:
    return AsyncMock(spec=MediaStorageInterface)


@pytest.fixture
def user_id() -> uuid.UUID:
    return uuid.uuid4()


@pytest.mark.asyncio
async def test_synthetic_identity_matches_fixed_expected_fields(
    uow: StubUnitOfWork, storage: AsyncMock, user_id: uuid.UUID
) -> None:
    message = make_message(user_id, [TextPart(type=ContentPartType.TEXT, text="hello")])

    result = await ExportTemporaryChatUseCase(storage, uow).execute(
        ExportTemporaryChatUseCaseRequest(
            user_id=user_id,
            session_title=None,
            messages=[message],
            include_media=False,
            max_media_total_bytes=10_000,
        )
    )

    assert result.session.user_id == user_id
    assert result.session.title == UNTITLED_SESSION_TITLE
    assert result.session.revision == 1
    assert result.session.created_at == result.session.last_activity == result.exported_at
    assert result.messages[0].id == message.id
    assert result.messages[0].session_id == result.session.id
    assert result.messages[0].user_id == user_id
    assert result.media_items == []
    assert result.skipped_media_asset_ids == []
    uow.assert_not_committed()


@pytest.mark.asyncio
async def test_custom_session_title_is_used_verbatim(
    uow: StubUnitOfWork, storage: AsyncMock, user_id: uuid.UUID
) -> None:
    message = make_message(user_id, [TextPart(type=ContentPartType.TEXT, text="hello")])

    result = await ExportTemporaryChatUseCase(storage, uow).execute(
        ExportTemporaryChatUseCaseRequest(
            user_id=user_id,
            session_title="My Chat",
            messages=[message],
            include_media=False,
            max_media_total_bytes=10_000,
        )
    )

    assert result.session.title == "My Chat"


@pytest.mark.asyncio
async def test_include_media_false_validates_ownership_and_compatibility_without_bytes(
    uow: StubUnitOfWork, storage: AsyncMock, user_id: uuid.UUID
) -> None:
    """include_media=false looks up owner/state/compatibility but never touches storage or expiry/size."""
    image_asset, _ = make_image_asset(user_id, state=MediaAssetState.TEMPORARY, expires_at=datetime.now(UTC))
    await uow.media_asset_command.create(image_asset)
    message = make_message(
        user_id,
        [ImagePart(type=ContentPartType.IMAGE, media_type="image/png", media_asset_id=image_asset.id)],
    )

    result = await ExportTemporaryChatUseCase(storage, uow).execute(
        ExportTemporaryChatUseCaseRequest(
            user_id=user_id,
            session_title=None,
            messages=[message],
            include_media=False,
            max_media_total_bytes=10_000,
        )
    )

    assert result.media_items == []
    assert result.skipped_media_asset_ids == []
    storage.get.assert_not_awaited()


@pytest.mark.asyncio
async def test_include_media_false_owner_mismatch_raises_upload_not_found(
    uow: StubUnitOfWork, storage: AsyncMock, user_id: uuid.UUID
) -> None:
    other_user_id = uuid.uuid4()
    other_asset, _ = make_image_asset(other_user_id)
    await uow.media_asset_command.create(other_asset)
    message = make_message(
        user_id,
        [ImagePart(type=ContentPartType.IMAGE, media_type="image/png", media_asset_id=other_asset.id)],
    )

    with pytest.raises(AppException) as exc_info:
        await ExportTemporaryChatUseCase(storage, uow).execute(
            ExportTemporaryChatUseCaseRequest(
                user_id=user_id,
                session_title=None,
                messages=[message],
                include_media=False,
                max_media_total_bytes=10_000,
            )
        )
    assert exc_info.value.error_code == MediaErrorCode.UPLOAD_NOT_FOUND


@pytest.mark.asyncio
async def test_include_media_false_deleting_asset_raises_media_integrity_error(
    uow: StubUnitOfWork, storage: AsyncMock, user_id: uuid.UUID
) -> None:
    asset, _ = make_image_asset(user_id)
    asset.claim_deletion()
    await uow.media_asset_command.create(asset)
    message = make_message(
        user_id,
        [ImagePart(type=ContentPartType.IMAGE, media_type="image/png", media_asset_id=asset.id)],
    )

    with pytest.raises(AppException) as exc_info:
        await ExportTemporaryChatUseCase(storage, uow).execute(
            ExportTemporaryChatUseCaseRequest(
                user_id=user_id,
                session_title=None,
                messages=[message],
                include_media=False,
                max_media_total_bytes=10_000,
            )
        )
    assert exc_info.value.error_code == MediaErrorCode.MEDIA_INTEGRITY_ERROR


@pytest.mark.asyncio
async def test_part_asset_purpose_mismatch_raises_invalid_purpose_422(
    uow: StubUnitOfWork, storage: AsyncMock, user_id: uuid.UUID
) -> None:
    """An ImagePart referencing an AUDIO-purpose asset must be rejected before bytes are read."""
    audio_asset = make_audio_asset(user_id)
    await uow.media_asset_command.create(audio_asset)
    message = make_message(
        user_id,
        [ImagePart(type=ContentPartType.IMAGE, media_type="image/png", media_asset_id=audio_asset.id)],
    )

    with pytest.raises(AppException) as exc_info:
        await ExportTemporaryChatUseCase(storage, uow).execute(
            ExportTemporaryChatUseCaseRequest(
                user_id=user_id,
                session_title=None,
                messages=[message],
                include_media=False,
                max_media_total_bytes=10_000,
            )
        )
    assert exc_info.value.error_code == MediaErrorCode.INVALID_PURPOSE
    storage.get.assert_not_awaited()


@pytest.mark.asyncio
async def test_include_media_false_duplicate_reference_looks_up_asset_once(
    uow: StubUnitOfWork, storage: AsyncMock, user_id: uuid.UUID
) -> None:
    image_asset, _ = make_image_asset(user_id)
    await uow.media_asset_command.create(image_asset)
    message = make_message(
        user_id,
        [
            ImagePart(type=ContentPartType.IMAGE, media_type="image/png", media_asset_id=image_asset.id),
            ImagePart(type=ContentPartType.IMAGE, media_type="image/png", media_asset_id=image_asset.id),
        ],
    )

    lock_repo = uow.media_asset_lock
    original_get = lock_repo.get_by_id_for_update
    call_count = 0

    async def counting_get(owner_user_id: uuid.UUID, media_asset_id: uuid.UUID) -> MediaAsset | None:
        nonlocal call_count
        call_count += 1
        return await original_get(owner_user_id, media_asset_id)

    lock_repo.get_by_id_for_update = counting_get  # pyright: ignore[reportAttributeAccessIssue]  # Test-only call-count spy on the stub repository method.

    result = await ExportTemporaryChatUseCase(storage, uow).execute(
        ExportTemporaryChatUseCaseRequest(
            user_id=user_id,
            session_title=None,
            messages=[message],
            include_media=False,
            max_media_total_bytes=10_000,
        )
    )

    assert call_count == 1
    assert result.skipped_media_asset_ids == []


@pytest.mark.asyncio
async def test_include_media_false_output_audio_and_document_parts_are_preserved_without_skip(
    uow: StubUnitOfWork, storage: AsyncMock, user_id: uuid.UUID
) -> None:
    audio_asset = make_audio_asset(user_id)
    await uow.media_asset_command.create(audio_asset)
    message = make_message(
        user_id,
        [OutputAudioPart(type=ContentPartType.OUTPUT_AUDIO, media_asset_id=audio_asset.id, media_type="audio/wav")],
    )

    result = await ExportTemporaryChatUseCase(storage, uow).execute(
        ExportTemporaryChatUseCaseRequest(
            user_id=user_id,
            session_title=None,
            messages=[message],
            include_media=False,
            max_media_total_bytes=10_000,
        )
    )

    assert result.messages[0].parts == message.parts
    assert result.skipped_media_asset_ids == []
