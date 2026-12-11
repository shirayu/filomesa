"""Unit tests for media key constraints and extraction utilities."""

from uuid import UUID

import pytest

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.media_constraints import (
    MediaKeyBuilder,
    ext_from_mime,
    extract_purpose_from_key,
)

USER_ID = UUID("123e4567-e89b-12d3-a456-426614174000")
UPLOAD_ID = UUID("987f6543-e21b-32d1-b654-246614174999")
MESSAGE_ID = UUID("55555555-5555-5555-5555-555555555555")
PART_ID = UUID("99999999-9999-9999-9999-999999999999")


class TestMediaKeyUtilities:
    @pytest.mark.parametrize(
        ("build", "expected"),
        [
            (
                lambda: MediaKeyBuilder.pending(USER_ID, "vision", UPLOAD_ID, "original", "jpg"),
                f"media/{USER_ID}/pending/vision/{UPLOAD_ID}/{UPLOAD_ID}.original.jpg",
            ),
            (
                lambda: MediaKeyBuilder.pending_prefix(USER_ID, "vision", UPLOAD_ID),
                f"media/{USER_ID}/pending/vision/{UPLOAD_ID}/",
            ),
            (
                lambda: MediaKeyBuilder.message(USER_ID, MESSAGE_ID, PART_ID, "resized", "png"),
                f"media/{USER_ID}/messages/{MESSAGE_ID}/{PART_ID}/{PART_ID}.resized.png",
            ),
            (
                lambda: MediaKeyBuilder.message_prefix(USER_ID, MESSAGE_ID),
                f"media/{USER_ID}/messages/{MESSAGE_ID}/",
            ),
            (
                lambda: MediaKeyBuilder.message_prefix(USER_ID, MESSAGE_ID, PART_ID),
                f"media/{USER_ID}/messages/{MESSAGE_ID}/{PART_ID}/",
            ),
            (
                lambda: MediaKeyBuilder.generated(USER_ID, MESSAGE_ID, PART_ID, "original", "webp"),
                f"media/{USER_ID}/generated/{MESSAGE_ID}/{PART_ID}/{PART_ID}.original.webp",
            ),
            (
                lambda: MediaKeyBuilder.generated_prefix(USER_ID, MESSAGE_ID),
                f"media/{USER_ID}/generated/{MESSAGE_ID}/",
            ),
            (
                lambda: MediaKeyBuilder.generated_prefix(USER_ID, MESSAGE_ID, PART_ID),
                f"media/{USER_ID}/generated/{MESSAGE_ID}/{PART_ID}/",
            ),
            (lambda: MediaKeyBuilder.user_prefix(USER_ID), f"media/{USER_ID}/"),
            (MediaKeyBuilder.system_prefix, "media/"),
        ],
    )
    def test_builder_preserves_current_key_and_prefix_layout(self, build: object, expected: str) -> None:
        """All current builder outputs are pinned before semantic typing."""
        assert callable(build)
        assert build() == expected

    def test_extract_purpose_from_key_valid(self) -> None:
        user_uuid = "123e4567-e89b-12d3-a456-426614174000"
        upload_uuid = "987f6543-e21b-32d1-b654-246614174999"

        # Vision purpose
        key_vision = f"media/{user_uuid}/pending/vision/{upload_uuid}/{upload_uuid}.original.jpg"
        assert extract_purpose_from_key(key_vision) == "vision"

        # Audio purpose
        key_audio = f"media/{user_uuid}/pending/audio/{upload_uuid}/{upload_uuid}.original.wav"
        assert extract_purpose_from_key(key_audio) == "audio"

    def test_extract_purpose_from_key_invalid(self) -> None:
        # Invalid segments or structure
        assert extract_purpose_from_key("invalid/key/structure") is None
        assert extract_purpose_from_key("media/user/pending") is None
        assert extract_purpose_from_key("media/user/pending/vision") is None
        assert extract_purpose_from_key("media/user/pending/vision/upload") is None
        # Wrong root
        assert extract_purpose_from_key("notmedia/user/pending/vision/upload/upload.original.jpg") is None
        # Wrong lifecycle segment (not pending)
        assert extract_purpose_from_key("media/user/messages/vision/upload/upload.original.jpg") is None

    def test_ext_from_mime_valid(self) -> None:
        assert ext_from_mime("image/jpeg") == "jpg"
        assert ext_from_mime("image/png") == "png"
        assert ext_from_mime("image/webp") == "webp"
        assert ext_from_mime("image/avif") == "avif"
        assert ext_from_mime("audio/wav") == "wav"
        assert ext_from_mime("audio/mpeg") == "mp3"
        assert ext_from_mime("audio/ogg") == "ogg"

    def test_ext_from_mime_invalid_raises(self) -> None:
        with pytest.raises(AppException) as exc_info:
            ext_from_mime("application/pdf")
        assert exc_info.value.error_code == "error.media.unsupportedMimeType"

    def test_generated_prefix_with_part_id(self) -> None:
        user_uuid = UUID("123e4567-e89b-12d3-a456-426614174000")
        msg_uuid = UUID("55555555-5555-5555-5555-555555555555")
        part_uuid = UUID("99999999-9999-9999-9999-999999999999")

        assert (
            MediaKeyBuilder.generated_prefix(user_uuid, msg_uuid, part_uuid)
            == f"media/{user_uuid}/generated/{msg_uuid}/{part_uuid}/"
        )
