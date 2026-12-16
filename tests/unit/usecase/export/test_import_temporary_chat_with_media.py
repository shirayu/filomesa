"""Tests for ZIP import into temporary chat state."""

import asyncio
import uuid
from datetime import UTC, datetime, timedelta, tzinfo
from unittest.mock import MagicMock

import pytest

import filomesa.usecase.export.import_temporary_chat_with_media as temporary_import_module
from filomesa.domain.constants import MediaSettingsDefaults
from filomesa.domain.services.audio_sanitizer import AudioSanitizerInterface
from filomesa.domain.value_objects.content_part import ImagePart
from filomesa.domain.value_objects.media_asset import MediaAssetState
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.usecase.export.import_chat_archive import read_archive
from filomesa.usecase.export.import_temporary_chat_with_media import (
    ImportTemporaryChatWithMediaUseCase,
    TemporaryImportChatWithMediaUseCaseRequest,
)
from tests.fakes.media_storage import FakeMediaStorage
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.export.test_import_chat_with_media import (
    SOURCE_MEMBER_BYTES,
    _archive_payload,
    _ImageTransformer,
    _reversed_self_fk_archive,
)


def _use_case(storage: FakeMediaStorage, uow: StubUnitOfWork) -> ImportTemporaryChatWithMediaUseCase:
    return ImportTemporaryChatWithMediaUseCase(
        storage,
        uow,
        _ImageTransformer(),
        MediaSettings(),
        audio_sanitizer=MagicMock(spec=AudioSanitizerInterface),
    )


@pytest.mark.asyncio
async def test_import_creates_expiring_assets_without_session_or_message_rows(monkeypatch: pytest.MonkeyPatch) -> None:
    fixed_now = datetime(2026, 1, 2, 3, 4, tzinfo=UTC)

    class FixedDatetime(datetime):
        @classmethod
        def now(cls, tz: tzinfo | None = None) -> datetime:
            return fixed_now if tz is not None else fixed_now.replace(tzinfo=None)

    monkeypatch.setattr(temporary_import_module, "datetime", FixedDatetime)
    user_id = uuid.uuid4()
    archive_data, source_media_id, _ = _archive_payload(user_id)
    archive_message_id = read_archive(archive_data).document.messages[0].id
    uow = StubUnitOfWork()
    storage = FakeMediaStorage()
    usecase = _use_case(storage, uow)

    request = TemporaryImportChatWithMediaUseCaseRequest(user_id=user_id, zip_data=archive_data)
    first = await usecase.execute(request)
    second = await usecase.execute(request)

    assets = list(uow.media_asset.assets.values())
    assert len(assets) == 2
    assert all(asset.state is MediaAssetState.TEMPORARY for asset in assets)
    expected_expiry = fixed_now + timedelta(hours=MediaSettingsDefaults.DEFAULT_UPLOAD_EXPIRATION_HOURS)
    assert {asset.expires_at for asset in assets} == {expected_expiry}
    assert not uow.chat_session_query._sessions
    assert not uow.chat_message_query._messages
    assert first.title == second.title == "Imported chat"
    assert first.messages[0].id != archive_message_id
    assert second.messages[0].id != first.messages[0].id
    first_part = first.messages[0].parts[1]
    assert isinstance(first_part, ImagePart)
    assert first_part.media_asset_id != source_media_id
    assert first_part.media_asset_id in first.media_part_metadata
    assert all(value == b"normalized-image:" + SOURCE_MEMBER_BYTES for value in storage.objects.values())
    uow.assert_committed()


@pytest.mark.asyncio
async def test_import_rekeys_messages_and_remaps_parent_and_source_references() -> None:
    user_id = uuid.uuid4()
    archive = _reversed_self_fk_archive(user_id)
    source_document = read_archive(archive).document.messages

    result = await _use_case(FakeMediaStorage(), StubUnitOfWork()).execute(
        TemporaryImportChatWithMediaUseCaseRequest(user_id=user_id, zip_data=archive)
    )

    assert [message.id for message in result.messages] != [message.id for message in source_document]
    dependent, source = result.messages
    assert dependent.parent_chat_message_id == source.id
    assert dependent.continuation_source_message_id == source.id
    assert dependent.edited_source_message_id == source.id


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", [RuntimeError("asset write failed"), asyncio.CancelledError()])
async def test_asset_failure_or_cancellation_deletes_stored_media(
    monkeypatch: pytest.MonkeyPatch, failure: BaseException
) -> None:
    user_id = uuid.uuid4()
    archive, _, _ = _archive_payload(user_id)
    uow = StubUnitOfWork()
    storage = FakeMediaStorage()

    async def fail_create(_asset: object) -> object:
        raise failure

    monkeypatch.setattr(uow.media_asset, "create", fail_create)

    with pytest.raises(type(failure)):
        await _use_case(storage, uow).execute(
            TemporaryImportChatWithMediaUseCaseRequest(user_id=user_id, zip_data=archive)
        )

    assert storage.objects == {}
    uow.assert_not_committed()
