"""Shared fixtures/helpers for ExportTemporaryChatUseCase tests.

Split across test_export_temporary_chat.py (identity + include_media=false
cases) and test_export_temporary_chat_media.py (include_media=true bytes
resolution cases) to stay under the backend-test line-count budget. Both
files share this module's asset/message builders so their fixture shape
stays identical.
"""

import uuid
from datetime import UTC, datetime

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.entities.media_asset import MediaAsset, MediaVariant
from filomesa.domain.value_objects.content_part import ContentPart
from filomesa.domain.value_objects.identifiers import ByteSize, UserId
from filomesa.domain.value_objects.media_asset import (
    AudioProperties,
    ImageProperties,
    MediaAssetState,
    MediaProcessingSource,
    MediaPurpose,
    MediaSource,
    MediaVariantKind,
)
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.domain.value_objects.message_role import MessageRole
from tests.unit.stubs.message_factory import make_text_message

UNTITLED_SESSION_TITLE = "Untitled Chat"


def make_image_asset(
    user_id: UserId,
    *,
    state: MediaAssetState = MediaAssetState.PERSISTENT,
    expires_at: datetime | None = None,
    size_bytes: ByteSize = 8,
) -> tuple[MediaAsset, bytes]:
    storage_key = MediaObjectKey(f"media/{user_id}/{uuid.uuid4()}/original.png")
    data = b"x" * size_bytes
    asset = MediaAsset(
        owner_user_id=user_id,
        source=MediaSource.UPLOAD,
        purpose=MediaPurpose.VISION,
        processing_source=MediaProcessingSource.RAW,
        state=state,
        original_filename="photo.png",
        source_size_bytes=size_bytes,
        created_at=datetime.now(UTC),
        expires_at=expires_at,
        variants=[
            MediaVariant(
                purpose=MediaPurpose.VISION,
                kind=MediaVariantKind.ORIGINAL,
                storage_key=storage_key,
                content_type="image/png",
                size_bytes=size_bytes,
                image_properties=ImageProperties(width=10, height=10),
            )
        ],
    )
    return asset, data


def make_audio_asset(user_id: UserId, *, purpose: MediaPurpose = MediaPurpose.AUDIO) -> MediaAsset:
    storage_key = MediaObjectKey(f"media/{user_id}/{uuid.uuid4()}/original.wav")
    return MediaAsset(
        owner_user_id=user_id,
        source=MediaSource.UPLOAD,
        purpose=purpose,
        processing_source=MediaProcessingSource.RAW,
        state=MediaAssetState.PERSISTENT,
        original_filename="voice.wav",
        source_size_bytes=4,
        created_at=datetime.now(UTC),
        variants=[
            MediaVariant(
                purpose=purpose,
                kind=MediaVariantKind.ORIGINAL,
                storage_key=storage_key,
                content_type="audio/wav",
                size_bytes=4,
                audio_properties=AudioProperties(duration_seconds=1.0) if purpose is MediaPurpose.AUDIO else None,
            )
        ],
    )


def make_document_asset(user_id: UserId) -> MediaAsset:
    storage_key = MediaObjectKey(f"media/{user_id}/{uuid.uuid4()}/original.pdf")
    return MediaAsset(
        owner_user_id=user_id,
        source=MediaSource.UPLOAD,
        purpose=MediaPurpose.DOCUMENT,
        processing_source=MediaProcessingSource.RAW,
        state=MediaAssetState.PERSISTENT,
        original_filename="file.pdf",
        source_size_bytes=4,
        created_at=datetime.now(UTC),
        variants=[
            MediaVariant(
                purpose=MediaPurpose.DOCUMENT,
                kind=MediaVariantKind.ORIGINAL,
                storage_key=storage_key,
                content_type="application/pdf",
                size_bytes=4,
            )
        ],
    )


def make_message(user_id: UserId, parts: list[ContentPart]) -> ChatMessage:
    message = make_text_message(MessageRole.USER, "hi", message_id=uuid.uuid4(), user_id=user_id)
    message.parts = parts
    message.created_at = datetime.now(UTC)
    return message
