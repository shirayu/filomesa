"""Tests for media persistence during portable chat import."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

import filomesa.usecase.export.import_chat_media as media_module
from filomesa.domain.errors.codes import MediaErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.audio_sanitizer import AudioSanitizerInterface
from filomesa.domain.services.image_transformer import ImageTransformerInterface
from filomesa.domain.services.media_storage import AudioProperties, MediaStorageInterface
from filomesa.domain.value_objects.media_asset import MediaAssetState, MediaPurpose
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.usecase.export.import_chat_archive import MediaImportSpec
from filomesa.usecase.export.import_chat_media import ImportMediaPersister
from tests.fakes.media_storage import FakeMediaStorage
from tests.unit.stubs.unit_of_work import StubUnitOfWork


def _audio_spec(data: bytes = b"raw-audio") -> MediaImportSpec:
    return MediaImportSpec(
        source_media_asset_id=uuid4(),
        relative_path="media/audio.mp3",
        data=data,
        content_type="audio/mpeg",
        original_filename="audio.mp3",
        purpose=MediaPurpose.AUDIO,
    )


async def _sanitize_audio_with_duration(content_type: str, _data: bytes) -> tuple[bytes, str, str, AudioProperties]:
    return b"clean-audio", content_type, "mp3", AudioProperties(duration_seconds=1.5)


async def _sanitize_audio_without_duration(*_args: object) -> tuple[bytes, str, str, None]:
    return b"clean", "audio/mpeg", "mp3", None


@pytest.mark.asyncio
async def test_persist_audio_sanitizes_and_records_audio_variant(monkeypatch: pytest.MonkeyPatch) -> None:
    storage = FakeMediaStorage()
    uow = StubUnitOfWork()

    asset_id, content_type, keys = await ImportMediaPersister(
        storage,
        uow,
        MagicMock(spec=ImageTransformerInterface),
        MagicMock(spec=AudioSanitizerInterface, sanitize=_sanitize_audio_with_duration),
    ).persist(_audio_spec(), uuid4(), state=MediaAssetState.PERSISTENT, expires_at=None)

    assert content_type == "audio/mpeg"
    assert len(keys) == 1
    assert len(uow.media_asset.assets) == 1
    assert next(iter(storage.objects.values())) == b"clean-audio"
    assert next(iter(uow.media_asset.assets.values())).variants[0].audio_properties is not None
    assert asset_id in uow.media_asset.assets


@pytest.mark.asyncio
@pytest.mark.parametrize("original_filename", ["audio.mp3", None])
async def test_persist_audio_records_member_length_and_document_filename_not_sanitized_values(
    monkeypatch: pytest.MonkeyPatch, original_filename: str | None
) -> None:
    uow = StubUnitOfWork()

    spec = _audio_spec(b"raw-audio-member").model_copy(update={"original_filename": original_filename})

    await ImportMediaPersister(
        FakeMediaStorage(),
        uow,
        MagicMock(spec=ImageTransformerInterface),
        MagicMock(spec=AudioSanitizerInterface, sanitize=_sanitize_audio_with_duration),
    ).persist(spec, uuid4(), state=MediaAssetState.PERSISTENT, expires_at=None)

    (asset,) = uow.media_asset.assets.values()
    # The archive member has 16 bytes; the sanitized stored audio ("clean-audio") has 11.
    assert asset.source_size_bytes == 16
    assert asset.variants[0].size_bytes == 11
    assert asset.original_filename == original_filename


@pytest.mark.asyncio
async def test_persist_audio_rejects_size_and_missing_duration(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(media_module, "AUDIO_MAX_BYTES", 1)
    with pytest.raises(AppException) as too_large:
        await ImportMediaPersister(
            FakeMediaStorage(),
            StubUnitOfWork(),
            MagicMock(spec=ImageTransformerInterface),
            MagicMock(spec=AudioSanitizerInterface),
        ).persist(_audio_spec(b"12"), uuid4(), state=MediaAssetState.PERSISTENT, expires_at=None)
    assert too_large.value.error_code is MediaErrorCode.FILE_TOO_LARGE

    monkeypatch.setattr(media_module, "AUDIO_MAX_BYTES", 100)

    with pytest.raises(AppException) as no_duration:
        await ImportMediaPersister(
            FakeMediaStorage(),
            StubUnitOfWork(),
            MagicMock(spec=ImageTransformerInterface),
            MagicMock(spec=AudioSanitizerInterface, sanitize=_sanitize_audio_without_duration),
        ).persist(_audio_spec(), uuid4(), state=MediaAssetState.PERSISTENT, expires_at=None)
    assert no_duration.value.error_code is MediaErrorCode.MEDIA_INTEGRITY_ERROR


@pytest.mark.asyncio
async def test_delete_stored_keys_keeps_original_failure_when_cleanup_fails() -> None:
    storage = FakeMediaStorage()
    storage.delete = AsyncMock(spec=MediaStorageInterface, side_effect=RuntimeError("cleanup failed"))
    key = MediaObjectKey("media/user/asset/original.mp3")

    await ImportMediaPersister(
        storage,
        StubUnitOfWork(),
        MagicMock(spec=ImageTransformerInterface),
        MagicMock(spec=AudioSanitizerInterface),
    ).delete_stored_keys([key], cause=RuntimeError("import failed"))

    storage.delete.assert_awaited_once_with(key)


@pytest.mark.asyncio
async def test_persist_image_rejects_oversized_import_before_transform(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(media_module, "IMAGE_MAX_BYTES", 1)
    transformer = AsyncMock(spec=ImageTransformerInterface)
    spec = MediaImportSpec(
        source_media_asset_id=uuid4(),
        relative_path="media/image.png",
        data=b"12",
        content_type="image/png",
        original_filename="image.png",
        purpose=MediaPurpose.VISION,
    )

    with pytest.raises(AppException) as exc_info:
        await ImportMediaPersister(
            FakeMediaStorage(), StubUnitOfWork(), transformer, MagicMock(spec=AudioSanitizerInterface)
        ).persist(spec, uuid4(), state=MediaAssetState.PERSISTENT, expires_at=None)

    assert exc_info.value.error_code is MediaErrorCode.FILE_TOO_LARGE
    transformer.transform.assert_not_awaited()
