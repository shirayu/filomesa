"""Shared fixtures/helpers for POST /api/sessions/export/temp route tests.

Split across test_temporary_chat_export.py (response matrix, synthetic
identity, ZIP member independent-oracle check, read-only assertion) and
test_temporary_chat_export_matrix.py (error status/media failure matrix
cases) to stay under the backend-test line-count budget. Both files share
this module's asset/message/response-call builders so their fixture shape
stays identical.
"""

import uuid
from datetime import UTC, datetime
from typing import Any

from fastapi import Response

from filomesa.domain.entities.media_asset import MediaAsset, MediaVariant
from filomesa.domain.entities.user import User
from filomesa.domain.value_objects.content_part import ContentPartType, TextPart
from filomesa.domain.value_objects.identifiers import UserId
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
from filomesa.domain.value_objects.user_setting_enums import ChatExportFormat
from filomesa.presentation.api.chat_export_temp import export_temporary_chat
from filomesa.presentation.dependencies.export_dependencies import get_export_temporary_chat_usecase
from filomesa.presentation.schemas.requests.export import ExportTemporaryChatMessage, ExportTemporaryChatRequest
from tests.fakes.media_storage import FakeMediaStorage
from tests.settings_factory import make_test_settings
from tests.unit.stubs.unit_of_work import StubUnitOfWork


def image_asset(
    user_id: UserId,
    *,
    state: MediaAssetState = MediaAssetState.PERSISTENT,
    expires_at: datetime | None = None,
) -> MediaAsset:
    storage_key = MediaObjectKey(f"media/{user_id}/{uuid.uuid4()}/original.png")
    return MediaAsset(
        owner_user_id=user_id,
        source=MediaSource.UPLOAD,
        purpose=MediaPurpose.VISION,
        processing_source=MediaProcessingSource.RAW,
        state=state,
        original_filename="photo.png",
        source_size_bytes=8,
        created_at=datetime.now(UTC),
        expires_at=expires_at,
        variants=[
            MediaVariant(
                purpose=MediaPurpose.VISION,
                kind=MediaVariantKind.ORIGINAL,
                storage_key=storage_key,
                content_type="image/png",
                size_bytes=8,
                image_properties=ImageProperties(width=10, height=10),
            )
        ],
    )


def audio_asset(user_id: UserId) -> MediaAsset:
    storage_key = MediaObjectKey(f"media/{user_id}/{uuid.uuid4()}/original.wav")
    return MediaAsset(
        owner_user_id=user_id,
        source=MediaSource.UPLOAD,
        purpose=MediaPurpose.AUDIO,
        processing_source=MediaProcessingSource.RAW,
        state=MediaAssetState.PERSISTENT,
        original_filename="voice.wav",
        source_size_bytes=4,
        created_at=datetime.now(UTC),
        variants=[
            MediaVariant(
                purpose=MediaPurpose.AUDIO,
                kind=MediaVariantKind.ORIGINAL,
                storage_key=storage_key,
                content_type="audio/wav",
                size_bytes=4,
                audio_properties=AudioProperties(duration_seconds=1.0),
            )
        ],
    )


def text_message() -> ExportTemporaryChatMessage:
    return ExportTemporaryChatMessage(
        id=uuid.uuid4(),
        parent_chat_message_id=None,
        created_at=datetime.now(UTC),
        role=MessageRole.USER,
        parts=[TextPart(type=ContentPartType.TEXT, text="hello")],
    )


def response_body_bytes(response: Response) -> bytes:
    """Narrow Response.body (bytes | memoryview) to bytes for json.loads/tomllib/decode callers."""
    assert isinstance(response.body, bytes)
    return response.body


async def call_export_temporary_chat(
    body: ExportTemporaryChatRequest,
    *,
    user: User,
    uow: StubUnitOfWork,
    storage: FakeMediaStorage,
    format: ChatExportFormat = ChatExportFormat.JSON,
    include_media: bool = False,
    settings: Any = None,
):
    usecase = get_export_temporary_chat_usecase(storage=storage, uow=uow)
    return await export_temporary_chat(
        body=body,
        format=format,
        include_media=include_media,
        current_user=user,
        usecase=usecase,
        settings=settings if settings is not None else make_test_settings(),
    )
