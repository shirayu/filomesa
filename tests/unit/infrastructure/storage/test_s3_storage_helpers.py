"""Unit tests for S3 storage helper functions and extra edge cases."""

from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest

from filomesa.domain.services.media_storage import AudioProperties, BlobAttributes, ImageProperties
from filomesa.domain.value_objects.media_object_key import MediaObjectPrefix
from filomesa.infrastructure.storage.s3 import S3StorageService
from tests.unit.infrastructure.storage.test_s3_storage import (
    _make_mock_session,
    _make_settings,
    _patch_aioboto3,
)


class TestS3Helpers:
    """Unit tests for private S3 storage utility functions."""

    def test_encode_storage_metadata_with_audio(self) -> None:
        from filomesa.infrastructure.storage._s3_helpers import encode_storage_metadata as _encode_storage_metadata

        attrs = BlobAttributes(original_filename="audio.mp3")
        audio = AudioProperties(duration_seconds=123.45)
        metadata = _encode_storage_metadata(attrs, image_properties=None, audio_properties=audio)
        assert metadata == {
            "audio-duration-seconds": "123.45",
        }

    def test_encode_storage_metadata_omits_original_filename(self) -> None:
        from filomesa.infrastructure.storage._s3_helpers import encode_storage_metadata as _encode_storage_metadata

        attrs = BlobAttributes(original_filename="photo.jpg")

        metadata = _encode_storage_metadata(
            attrs,
            image_properties=ImageProperties(width=640, height=480),
            audio_properties=None,
        )

        assert metadata == {
            "image-width": "640",
            "image-height": "480",
        }

    def test_encode_storage_metadata_omits_non_ascii_original_filename(self) -> None:
        from filomesa.infrastructure.storage._s3_helpers import encode_storage_metadata as _encode_storage_metadata

        attrs = BlobAttributes(original_filename="\u304a\u306d\u304c\u3044.png")

        metadata = _encode_storage_metadata(
            attrs,
            image_properties=ImageProperties(width=255, height=213),
            audio_properties=None,
        )

        assert "original-filename" not in metadata
        assert all(item.encode("ascii") for pair in metadata.items() for item in pair)

    def test_decode_storage_metadata_ignores_legacy_original_filename(self) -> None:
        from filomesa.infrastructure.storage._s3_helpers import decode_storage_metadata as _decode_storage_metadata

        attrs, img, audio = _decode_storage_metadata(
            {
                "original-filename": "legacy%20name.png",
                "image-width": "640",
                "image-height": "480",
                "audio-duration-seconds": "12.5",
            }
        )

        assert attrs == BlobAttributes()
        assert img == ImageProperties(width=640, height=480)
        assert audio == AudioProperties(duration_seconds=12.5)

    def test_decode_storage_metadata_scenarios(self) -> None:
        from filomesa.infrastructure.storage._s3_helpers import decode_storage_metadata as _decode_storage_metadata

        # Case 1: Audio properties decoding
        metadata = {"audio-duration-seconds": "45.67"}
        attrs, img, audio = _decode_storage_metadata(metadata)
        assert audio == AudioProperties(duration_seconds=45.67)
        assert img is None

        # Case 2: Only image-width, no image-height (incomplete image properties)
        metadata = {"image-width": "100"}
        attrs, img, audio = _decode_storage_metadata(metadata)
        assert img is None

        # Case 3: Metadata is not a dict
        attrs, img, audio = _decode_storage_metadata(None)
        assert attrs == BlobAttributes(original_filename=None)
        assert img is None
        assert audio is None

    def test_coerce_datetime_scenarios(self) -> None:
        from filomesa.infrastructure.storage._s3_helpers import coerce_datetime as _coerce_datetime

        # Case 1: timezone-naive datetime
        naive = datetime(2026, 1, 1, 0, 0, 0)
        coerced = _coerce_datetime(naive)
        assert coerced.tzinfo == UTC

        # Case 2: timezone-aware datetime (should return as is)
        aware = datetime(2026, 1, 1, 0, 0, 0, tzinfo=UTC)
        coerced = _coerce_datetime(aware)
        assert coerced == aware

        # Case 3: non-datetime value
        coerced = _coerce_datetime("not a datetime")
        assert coerced == datetime.fromtimestamp(0, tz=UTC)

    def test_pending_lifecycle_tag_is_based_on_key_lifecycle(self) -> None:
        from filomesa.infrastructure.storage._s3_helpers import object_tagging_for_key as _object_tagging_for_key

        assert _object_tagging_for_key("media/u/pending/vision/upload/upload.original.jpg") == (
            "filomesa-media-lifecycle=pending"
        )
        assert _object_tagging_for_key("media/u/messages/message/part/part.original.jpg") is None

    def test_copy_object_kwargs_replaces_tags_for_destination_key(self) -> None:
        from filomesa.infrastructure.storage._s3_helpers import copy_object_kwargs as _copy_object_kwargs

        promoted = _copy_object_kwargs(
            "bucket",
            "media/u/pending/vision/upload/upload.original.jpg",
            "media/u/messages/message/part/part.original.jpg",
        )
        assert promoted["MetadataDirective"] == "COPY"
        assert promoted["TaggingDirective"] == "REPLACE"
        assert "Tagging" not in promoted

        pending = _copy_object_kwargs(
            "bucket",
            "media/u/messages/message/part/part.original.jpg",
            "media/u/pending/vision/upload/upload.original.jpg",
        )
        assert pending["Tagging"] == "filomesa-media-lifecycle=pending"


class TestS3StorageServiceListObjectsCursorNaive:
    @pytest.mark.asyncio
    async def test_list_objects_without_cursor(self) -> None:
        client = MagicMock()
        client.list_objects_v2 = AsyncMock(
            return_value={
                "Contents": [
                    {
                        "Key": "media/u/a.jpg",
                        "Size": 123,
                        "LastModified": datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC),
                    }
                ],
            }
        )
        client.head_object = AsyncMock(
            return_value={
                "ContentType": "image/jpeg",
                "Metadata": {},
            }
        )
        mock_aioboto3 = _make_mock_session(client)

        svc = S3StorageService(_make_settings())
        with _patch_aioboto3(mock_aioboto3):
            # Pass no cursor
            await svc.list_objects(MediaObjectPrefix("media/u/"), limit=10)

        client.list_objects_v2.assert_awaited_once_with(
            Bucket="test-bucket",
            Prefix="media/u/",
            MaxKeys=10,
        )
