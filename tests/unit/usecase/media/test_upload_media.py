"""Unit tests for UploadMediaUseCase."""

import io
import logging
import uuid
import wave
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from PIL import Image

from filomesa.domain.errors.codes import MediaErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.media_asset_repository import MediaAssetCommandRepositoryInterface
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.infrastructure.media.audio_sanitizer import AudioSanitizer
from filomesa.infrastructure.media.image_transformer import PillowImageTransformer
from filomesa.presentation.schemas.requests.media import UploadPurpose
from filomesa.usecase.media.upload_media import UploadMediaUseCase
from filomesa.usecase.media.upload_media_storage import put_storage_object
from tests.factories import validate_string


def create_dummy_image(format: str = "JPEG") -> bytes:
    img = Image.new("RGB", (1, 1), color="white")
    out = io.BytesIO()
    img.save(out, format=format)
    return out.getvalue()


def create_dummy_wav() -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(44100)
        w.writeframes(b"\x00" * 100)
    return out.getvalue()


@pytest.fixture
def mock_storage() -> AsyncMock:
    return AsyncMock(spec=MediaStorageInterface)


@pytest.fixture
def usecase(mock_storage: AsyncMock) -> UploadMediaUseCase:
    uow = AsyncMock(spec=UnitOfWorkInterface)
    uow.__aenter__.return_value = uow
    uow.media_asset_command = SimpleNamespace(create=AsyncMock(spec=MediaAssetCommandRepositoryInterface.create))
    return UploadMediaUseCase(mock_storage, uow, PillowImageTransformer(max_workers=1), AudioSanitizer())


@pytest.fixture
def user_id() -> uuid.UUID:
    return uuid.uuid4()


class TestUploadMediaUseCase:
    @pytest.mark.asyncio
    async def test_default_upload_expiration_remains_twenty_four_hours(
        self, usecase: UploadMediaUseCase, user_id: uuid.UUID
    ) -> None:
        started_at = datetime.now(UTC)

        result = await usecase.execute(
            user_id=user_id,
            purpose=UploadPurpose.AUDIO,
            content_type="audio/wav",
            source_size_bytes=2048,
            data=io.BytesIO(create_dummy_wav()),
            filename="speech.wav",
        )

        finished_at = datetime.now(UTC)
        assert started_at + timedelta(hours=24) <= result.expires_at
        assert result.expires_at <= finished_at + timedelta(hours=24)

    @pytest.mark.asyncio
    async def test_vision_upload_success(
        self, usecase: UploadMediaUseCase, mock_storage: AsyncMock, user_id: uuid.UUID
    ) -> None:
        result = await usecase.execute(
            user_id=user_id,
            purpose=UploadPurpose.VISION,
            content_type="image/jpeg",
            source_size_bytes=1024,
            data=io.BytesIO(create_dummy_image("JPEG")),
            filename="photo.jpg",
        )
        key = mock_storage.put.call_args.args[0]
        assert key == f"media/{user_id}/{result.media_asset_id}/original.avif"
        mock_storage.put.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_vision_upload_preserves_non_ascii_filename_at_storage_boundary(
        self, usecase: UploadMediaUseCase, mock_storage: AsyncMock, user_id: uuid.UUID
    ) -> None:
        filename = "\u304a\u306d\u304c\u3044.png"

        await usecase.execute(
            user_id=user_id,
            purpose=UploadPurpose.VISION,
            content_type="image/png",
            source_size_bytes=1024,
            data=io.BytesIO(create_dummy_image("PNG")),
            filename=filename,
        )

        attributes = mock_storage.put.call_args.kwargs["attributes"]
        assert attributes.original_filename == filename

    @pytest.mark.asyncio
    async def test_audio_upload_success(
        self, usecase: UploadMediaUseCase, mock_storage: AsyncMock, user_id: uuid.UUID
    ) -> None:
        result = await usecase.execute(
            user_id=user_id,
            purpose=UploadPurpose.AUDIO,
            content_type="audio/wav",
            source_size_bytes=2048,
            data=io.BytesIO(create_dummy_wav()),
            filename="speech.wav",
        )
        key = mock_storage.put.call_args.args[0]
        assert key == f"media/{user_id}/{result.media_asset_id}/original.wav"

    @pytest.mark.asyncio
    async def test_unsupported_mime_type_raises(self, usecase: UploadMediaUseCase, user_id: uuid.UUID) -> None:
        with pytest.raises(AppException) as exc_info:
            await usecase.execute(
                user_id=user_id,
                purpose=UploadPurpose.VISION,
                content_type="application/pdf",
                source_size_bytes=100,
                data=io.BytesIO(b"pdf"),
                filename="doc.pdf",
            )
        assert exc_info.value.error_code == MediaErrorCode.UNSUPPORTED_MIME_TYPE

    @pytest.mark.asyncio
    async def test_image_too_large_raises(self, usecase: UploadMediaUseCase, user_id: uuid.UUID) -> None:
        with pytest.raises(AppException) as exc_info:
            await usecase.execute(
                user_id=user_id,
                purpose=UploadPurpose.VISION,
                content_type="image/png",
                source_size_bytes=21 * 1024 * 1024,
                data=io.BytesIO(create_dummy_image("PNG")),
                filename="huge.png",
            )
        assert exc_info.value.error_code == MediaErrorCode.FILE_TOO_LARGE

    @pytest.mark.asyncio
    async def test_audio_too_large_raises(self, usecase: UploadMediaUseCase, user_id: uuid.UUID) -> None:
        with pytest.raises(AppException) as exc_info:
            await usecase.execute(
                user_id=user_id,
                purpose=UploadPurpose.AUDIO,
                content_type="audio/mpeg",
                source_size_bytes=26 * 1024 * 1024,
                data=io.BytesIO(create_dummy_wav()),
                filename="big.mp3",
            )
        assert exc_info.value.error_code == MediaErrorCode.FILE_TOO_LARGE

    @pytest.mark.asyncio
    async def test_audio_unsupported_mime_type_raises(self, usecase: UploadMediaUseCase, user_id: uuid.UUID) -> None:
        with pytest.raises(AppException) as exc_info:
            await usecase.execute(
                user_id=user_id,
                purpose=UploadPurpose.AUDIO,
                content_type="application/pdf",
                source_size_bytes=100,
                data=io.BytesIO(b"pdf"),
                filename="doc.pdf",
            )
        assert exc_info.value.error_code == MediaErrorCode.UNSUPPORTED_MIME_TYPE

    @pytest.mark.asyncio
    async def test_invalid_purpose_raises(self, usecase: UploadMediaUseCase, user_id: uuid.UUID) -> None:
        with pytest.raises(AppException) as exc_info:
            await usecase.execute(
                user_id=user_id,
                purpose="invalid_purpose",  # pyright: ignore[reportArgumentType]  # deliberate bad value to hit else-branch
                content_type="image/jpeg",
                source_size_bytes=100,
                data=io.BytesIO(create_dummy_image("JPEG")),
                filename="img.jpg",
            )
        assert exc_info.value.error_code == MediaErrorCode.INVALID_PURPOSE

    @pytest.mark.asyncio
    async def test_filename_path_traversal_stripped(
        self, usecase: UploadMediaUseCase, mock_storage: AsyncMock, user_id: uuid.UUID
    ) -> None:
        result = await usecase.execute(
            user_id=user_id,
            purpose=UploadPurpose.VISION,
            content_type="image/jpeg",
            source_size_bytes=100,
            data=io.BytesIO(create_dummy_image("JPEG")),
            filename="../../etc/passwd",
        )
        key = mock_storage.put.call_args.args[0]
        assert key == f"media/{user_id}/{result.media_asset_id}/original.avif"
        assert "passwd" not in key
        assert ".." not in key

    @pytest.mark.asyncio
    async def test_upload_rollback_on_db_error(
        self, usecase: UploadMediaUseCase, mock_storage: AsyncMock, user_id: uuid.UUID
    ) -> None:
        usecase._uow.commit = AsyncMock(spec=UnitOfWorkInterface.commit, side_effect=Exception("DB error"))

        with pytest.raises(Exception, match="DB error"):
            await usecase.execute(
                user_id=user_id,
                purpose=UploadPurpose.VISION,
                content_type="image/jpeg",
                source_size_bytes=1024,
                data=io.BytesIO(create_dummy_image("JPEG")),
                filename="photo.jpg",
            )

        # storage.put was called, and subsequently storage.delete was called to rollback
        mock_storage.put.assert_awaited()
        mock_storage.delete.assert_awaited()

    @pytest.mark.asyncio
    async def test_upload_rollback_ignores_storage_delete_error(
        self, usecase: UploadMediaUseCase, mock_storage: AsyncMock, user_id: uuid.UUID, caplog: pytest.LogCaptureFixture
    ) -> None:
        usecase._uow.commit = AsyncMock(spec=UnitOfWorkInterface.commit, side_effect=Exception("DB error"))
        mock_storage.delete = AsyncMock(
            spec=MediaStorageInterface.delete, side_effect=Exception("Storage delete error")
        )

        with caplog.at_level(logging.WARNING, logger="filomesa.usecase.media.upload_media_storage"):
            with pytest.raises(Exception, match="DB error"):
                await usecase.execute(
                    user_id=user_id,
                    purpose=UploadPurpose.VISION,
                    content_type="image/jpeg",
                    source_size_bytes=1024,
                    data=io.BytesIO(create_dummy_image("JPEG")),
                    filename="photo.jpg",
                )

        mock_storage.put.assert_awaited()
        mock_storage.delete.assert_awaited()
        rollback_records = [
            record
            for record in caplog.records
            if record.message == "Failed to roll back uploaded media object after database create failure"
        ]
        assert len(rollback_records) == 1
        record = rollback_records[0]
        record_user_id = validate_string(record.__dict__["user_id"])
        record_storage_key = validate_string(record.__dict__["storage_key"])
        assert record_user_id == str(user_id)
        assert record_storage_key.startswith(f"media/{user_id}/")
        assert record_storage_key.endswith("/original.avif")
        assert validate_string(record.__dict__["media_asset_id"]) in record_storage_key
        assert record.__dict__["phase"] == "image_db_create"
        assert record.__dict__["event"] == "media_upload_rollback_cleanup_failed"

    @pytest.mark.asyncio
    async def test_storage_put_failure_maps_to_storage_error(
        self,
        usecase: UploadMediaUseCase,
        mock_storage: AsyncMock,
        user_id: uuid.UUID,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        mock_storage.put = AsyncMock(spec=MediaStorageInterface.put, side_effect=OSError("storage down"))

        with caplog.at_level(logging.WARNING, logger="filomesa.usecase.media.upload_media_storage"):
            with pytest.raises(AppException) as exc_info:
                await usecase.execute(
                    user_id=user_id,
                    purpose=UploadPurpose.VISION,
                    content_type="image/jpeg",
                    source_size_bytes=1024,
                    data=io.BytesIO(create_dummy_image("JPEG")),
                    filename="photo.jpg",
                )

        assert exc_info.value.error_code == MediaErrorCode.STORAGE_ERROR
        mock_storage.delete.assert_not_awaited()
        records = [record for record in caplog.records if record.message == "Failed to store uploaded media object"]
        assert len(records) == 1
        assert records[0].__dict__["event"] == "media_upload_storage_put_failed"
        assert records[0].__dict__["failure_phase"] == "storage_put"
        assert records[0].__dict__["cause_type"] == "OSError"
        assert records[0].__dict__["content_type"] == "image/avif"
        assert records[0].__dict__["original_filename"] == "photo.jpg"
        assert records[0].__dict__["storage_error_code"] is None

    @pytest.mark.asyncio
    async def test_put_storage_object_preserves_app_exception(self, mock_storage: AsyncMock) -> None:
        error = AppException(MediaErrorCode.STORAGE_ERROR, "storage refused")
        mock_storage.put = AsyncMock(spec=MediaStorageInterface.put, side_effect=error)

        with pytest.raises(AppException) as exc_info:
            await put_storage_object(
                storage=mock_storage,
                key=MediaObjectKey.parse("media/user/asset/original.avif"),
                data=io.BytesIO(b"data"),
                content_type="image/avif",
                filename="photo.avif",
            )

        assert exc_info.value is error

    @pytest.mark.asyncio
    async def test_upload_rollback_on_db_error_audio(
        self, usecase: UploadMediaUseCase, mock_storage: AsyncMock, user_id: uuid.UUID
    ) -> None:
        usecase._uow.commit = AsyncMock(spec=UnitOfWorkInterface.commit, side_effect=Exception("DB error"))

        with pytest.raises(Exception, match="DB error"):
            await usecase.execute(
                user_id=user_id,
                purpose=UploadPurpose.AUDIO,
                content_type="audio/wav",
                source_size_bytes=2048,
                data=io.BytesIO(create_dummy_wav()),
                filename="speech.wav",
            )

        # storage.put was called, and subsequently storage.delete was called to rollback
        mock_storage.put.assert_awaited()
        mock_storage.delete.assert_awaited()
