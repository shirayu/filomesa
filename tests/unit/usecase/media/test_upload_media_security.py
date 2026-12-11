"""Security and sanitization tests for UploadMediaUseCase."""

import io
import uuid
import wave
import zlib
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from PIL import Image

from filomesa.domain.errors.codes import MediaErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.media_asset_repository import MediaAssetCommandRepositoryInterface
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.infrastructure.media.audio_sanitizer import AudioSanitizer
from filomesa.infrastructure.media.image_transformer import PillowImageTransformer
from filomesa.presentation.schemas.requests.media import UploadPurpose
from filomesa.usecase.media.upload_media import UploadMediaUseCase


def create_dummy_image(format: str = "JPEG") -> bytes:
    img = Image.new("RGB", (1, 1), color="white")
    out = io.BytesIO()
    img.save(out, format=format)
    return out.getvalue()


def create_image_with_exif() -> bytes:
    img = Image.new("RGB", (1, 1), color="white")
    out = io.BytesIO()
    exif = img.getexif()
    exif[271] = "Dummy Camera"  # Make
    img.save(out, format="JPEG", exif=exif)
    return out.getvalue()


def create_pixel_flood_png() -> bytes:
    img = Image.new("RGB", (1, 1), color="white")
    out = io.BytesIO()
    img.save(out, format="PNG")
    png_data = bytearray(out.getvalue())

    # Set Width & Height in IHDR to 6000x6000 (0x00001770)
    png_data[16:20] = b"\x00\x00\x17\x70"
    png_data[20:24] = b"\x00\x00\x17\x70"

    # Recalculate CRC
    ihdr_data = png_data[12:29]
    new_crc = zlib.crc32(ihdr_data)
    png_data[29:33] = new_crc.to_bytes(4, byteorder="big")

    return bytes(png_data)


def create_wav_with_id3() -> bytes:
    from mutagen.id3 import TIT2
    from mutagen.wave import WAVE

    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(44100)
        w.writeframes(b"\x00" * 100)
    wav_data = out.getvalue()

    audio_io = io.BytesIO(wav_data)
    audio = WAVE(audio_io)
    audio.add_tags()
    assert audio.tags is not None
    audio.tags["TIT2"] = TIT2(encoding=3, text=["Test Title"])
    audio.save(audio_io)  # pyright: ignore[reportUnknownMemberType]  # mutagen lacks type stubs
    return audio_io.getvalue()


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


class TestUploadMediaSecurity:
    @pytest.mark.asyncio
    async def test_unsupported_mime_types_rejected(self, usecase: UploadMediaUseCase, user_id: uuid.UUID) -> None:
        # 1. Animation GIF (gif was removed from supported formats)
        with pytest.raises(AppException) as exc_info:
            await usecase.execute(
                user_id=user_id,
                purpose=UploadPurpose.VISION,
                content_type="image/gif",
                source_size_bytes=100,
                data=io.BytesIO(b"fake gif"),
                filename="animation.gif",
            )
        assert exc_info.value.error_code == MediaErrorCode.UNSUPPORTED_MIME_TYPE

        # 2. Audio MP4/M4A (mp4 was removed from supported formats)
        with pytest.raises(AppException) as exc_info:
            await usecase.execute(
                user_id=user_id,
                purpose=UploadPurpose.AUDIO,
                content_type="audio/mp4",
                source_size_bytes=100,
                data=io.BytesIO(b"fake m4a"),
                filename="music.m4a",
            )
        assert exc_info.value.error_code == MediaErrorCode.UNSUPPORTED_MIME_TYPE

    @pytest.mark.asyncio
    async def test_corrupted_or_fake_media_rejected(self, usecase: UploadMediaUseCase, user_id: uuid.UUID) -> None:
        # 1. Text disguised as JPEG
        with pytest.raises(AppException) as exc_info:
            await usecase.execute(
                user_id=user_id,
                purpose=UploadPurpose.VISION,
                content_type="image/jpeg",
                source_size_bytes=100,
                data=io.BytesIO(b"this is just plain text, not jpeg"),
                filename="fake.jpg",
            )
        assert exc_info.value.error_code == MediaErrorCode.UNSUPPORTED_MIME_TYPE

        # 2. Corrupt/random audio disguised as WAV
        with pytest.raises(AppException) as exc_info:
            await usecase.execute(
                user_id=user_id,
                purpose=UploadPurpose.AUDIO,
                content_type="audio/wav",
                source_size_bytes=100,
                data=io.BytesIO(b"random garbage bytes"),
                filename="fake.wav",
            )
        assert exc_info.value.error_code == MediaErrorCode.UNSUPPORTED_MIME_TYPE

    @pytest.mark.asyncio
    async def test_avif_remains_avif(
        self, usecase: UploadMediaUseCase, mock_storage: AsyncMock, user_id: uuid.UUID
    ) -> None:
        avif_data = create_dummy_image("AVIF")

        result = await usecase.execute(
            user_id=user_id,
            purpose=UploadPurpose.VISION,
            content_type="image/avif",
            source_size_bytes=len(avif_data),
            data=io.BytesIO(avif_data),
            filename="image.avif",
        )

        mock_storage.put.assert_awaited_once()
        call_args = mock_storage.put.call_args[0]
        assert call_args[0] == f"media/{user_id}/{result.media_asset_id}/original.avif"
        assert call_args[2] == "image/avif"

        saved_bytes = call_args[1].read()
        saved_img = Image.open(io.BytesIO(saved_bytes))
        assert saved_img.format == "AVIF"

    @pytest.mark.asyncio
    async def test_exif_metadata_removed(
        self, usecase: UploadMediaUseCase, mock_storage: AsyncMock, user_id: uuid.UUID
    ) -> None:
        jpeg_data = create_image_with_exif()
        # Verify the original has EXIF
        original_img = Image.open(io.BytesIO(jpeg_data))
        assert original_img.getexif()

        result = await usecase.execute(
            user_id=user_id,
            purpose=UploadPurpose.VISION,
            content_type="image/jpeg",
            source_size_bytes=len(jpeg_data),
            data=io.BytesIO(jpeg_data),
            filename="photo.jpg",
        )
        assert mock_storage.put.call_args.args[0] == f"media/{user_id}/{result.media_asset_id}/original.avif"

        mock_storage.put.assert_awaited_once()
        saved_bytes = mock_storage.put.call_args[0][1].read()

        # Verify EXIF is stripped
        saved_img = Image.open(io.BytesIO(saved_bytes))
        assert not saved_img.getexif()

    @pytest.mark.asyncio
    async def test_audio_metadata_removed(
        self, usecase: UploadMediaUseCase, mock_storage: AsyncMock, user_id: uuid.UUID
    ) -> None:
        import mutagen

        wav_data = create_wav_with_id3()
        # Verify the original has ID3 tags
        original_audio = mutagen.File(io.BytesIO(wav_data))  # pyright: ignore[reportUnknownMemberType]  # mutagen lacks type stubs
        assert original_audio is not None
        assert original_audio.tags is not None  # pyright: ignore[reportUnknownMemberType]  # mutagen lacks type stubs
        assert len(original_audio.tags) > 0  # pyright: ignore[reportUnknownMemberType, reportArgumentType]  # mutagen lacks type stubs

        result = await usecase.execute(
            user_id=user_id,
            purpose=UploadPurpose.AUDIO,
            content_type="audio/wav",
            source_size_bytes=len(wav_data),
            data=io.BytesIO(wav_data),
            filename="speech.wav",
        )
        assert mock_storage.put.call_args.args[0] == f"media/{user_id}/{result.media_asset_id}/original.wav"

        mock_storage.put.assert_awaited_once()
        saved_bytes = mock_storage.put.call_args[0][1].read()

        # Verify tags are deleted from saved WAV file
        saved_audio = mutagen.File(io.BytesIO(saved_bytes))  # pyright: ignore[reportUnknownMemberType]  # mutagen lacks type stubs
        assert saved_audio is not None
        assert saved_audio.tags is None or len(saved_audio.tags) == 0  # pyright: ignore[reportUnknownMemberType, reportArgumentType]  # mutagen lacks type stubs

    @pytest.mark.asyncio
    async def test_pixel_flood_protection(self, usecase: UploadMediaUseCase, user_id: uuid.UUID) -> None:
        huge_png_data = create_pixel_flood_png()

        with pytest.raises(AppException) as exc_info:
            await usecase.execute(
                user_id=user_id,
                purpose=UploadPurpose.VISION,
                content_type="image/png",
                source_size_bytes=len(huge_png_data),
                data=io.BytesIO(huge_png_data),
                filename="flood.png",
            )
        assert exc_info.value.error_code == MediaErrorCode.FILE_TOO_LARGE
        assert "resolution exceeds" in str(exc_info.value.message)

    @pytest.mark.asyncio
    async def test_invalid_purpose_rejected(self, usecase: UploadMediaUseCase, user_id: uuid.UUID) -> None:
        from unittest.mock import MagicMock

        from filomesa.presentation.schemas.requests.media import UploadPurpose

        invalid_purpose = MagicMock(spec=UploadPurpose)
        invalid_purpose.value = "invalid_purpose"

        with pytest.raises(AppException) as exc_info:
            usecase._validate(invalid_purpose, "image/jpeg", 100)
        assert exc_info.value.error_code == MediaErrorCode.INVALID_PURPOSE

    @pytest.mark.asyncio
    async def test_audio_sanitization_mutagen_error_handling(
        self, usecase: UploadMediaUseCase, user_id: uuid.UUID
    ) -> None:
        from unittest.mock import patch

        from mutagen import MutagenError

        with patch("mutagen.File", side_effect=MutagenError("Mock mutagen error")):
            with pytest.raises(AppException) as exc_info:
                await usecase.execute(
                    user_id=user_id,
                    purpose=UploadPurpose.AUDIO,
                    content_type="audio/wav",
                    source_size_bytes=100,
                    data=io.BytesIO(b"dummy audio data"),
                    filename="error.wav",
                )
            assert exc_info.value.error_code == MediaErrorCode.UNSUPPORTED_MIME_TYPE
            assert "Invalid audio file or unsupported format" in str(exc_info.value.message)

    @pytest.mark.asyncio
    @pytest.mark.parametrize("failure", ["mutagen", "generic"])
    async def test_audio_sanitization_failure_hides_library_exception_text(
        self, usecase: UploadMediaUseCase, user_id: uuid.UUID, failure: str
    ) -> None:
        from unittest.mock import patch

        from mutagen import MutagenError

        marker = "LIBMARKER-7f3c9a internal path /srv/secret"
        error = MutagenError(marker) if failure == "mutagen" else RuntimeError(marker)

        with patch("mutagen.File", side_effect=error):
            with pytest.raises(AppException) as exc_info:
                await usecase.execute(
                    user_id=user_id,
                    purpose=UploadPurpose.AUDIO,
                    content_type="audio/wav",
                    source_size_bytes=100,
                    data=io.BytesIO(b"dummy audio data"),
                    filename="error.wav",
                )

        assert exc_info.value.error_code == MediaErrorCode.UNSUPPORTED_MIME_TYPE
        assert marker not in str(exc_info.value.message)
        assert marker not in str(exc_info.value)
