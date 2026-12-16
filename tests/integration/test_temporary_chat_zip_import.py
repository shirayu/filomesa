"""Temporary ZIP import persists expiring media without creating chat records."""

import json
import uuid
import zipfile
from datetime import UTC, datetime, timedelta
from io import BytesIO
from unittest.mock import MagicMock

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.constants import MediaSettingsDefaults
from filomesa.domain.services.audio_sanitizer import AudioSanitizerInterface
from filomesa.domain.services.image_transformer import ImageTransformerInterface, TransformedImageVariant
from filomesa.domain.value_objects.media_asset import ImageProperties, MediaAssetState, MediaVariantKind
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.infrastructure.database.chat_models import ChatMessage as ChatMessageModel
from filomesa.infrastructure.database.chat_models import ChatSession as ChatSessionModel
from filomesa.infrastructure.database.media_models import MediaAssetModel
from filomesa.infrastructure.database.models import User
from filomesa.usecase.export.import_chat_with_media import ImportChatWithMediaUseCase, ImportChatWithMediaUseCaseRequest
from tests.fakes.media_storage import FakeMediaStorage
from tests.integration.runtime_write_test_utils import create_runtime_write_uow


class _ImageTransformer(ImageTransformerInterface):
    async def transform(self, raw_data: bytes) -> tuple[TransformedImageVariant, ...]:
        return (
            TransformedImageVariant(
                kind=MediaVariantKind.ORIGINAL,
                data=b"normalized:" + raw_data,
                content_type="image/avif",
                extension="avif",
                properties=ImageProperties(width=1, height=1),
            ),
        )

    def close(self) -> None:
        return None


def _archive(user_id: uuid.UUID) -> tuple[bytes, uuid.UUID, uuid.UUID]:
    session_id = uuid.uuid4()
    message_id = uuid.uuid4()
    media_id = uuid.uuid4()
    payload = {
        "export_info": {"exported_at": datetime.now(UTC).isoformat(), "format_version": "5.0"},
        "session": {
            "id": str(session_id),
            "user_id": str(user_id),
            "title": "Temporary import",
            "created_at": datetime.now(UTC).isoformat(),
            "last_activity": datetime.now(UTC).isoformat(),
            "revision": 1,
        },
        "messages": [
            {
                "id": str(message_id),
                "role": "user",
                "parts": [
                    {
                        "type": "image",
                        "media_type": "image/png",
                        "media_asset_id": str(media_id),
                        "export_relative_path": f"media/{media_id}_photo.png",
                        "filename": "photo.png",
                        "original_size_bytes": 7,
                    }
                ],
                "session_id": str(session_id),
                "user_id": str(user_id),
                "parent_chat_message_id": None,
                "created_at": datetime.now(UTC).isoformat(),
            }
        ],
    }
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("chat.json", json.dumps(payload))
        archive.writestr(f"media/{media_id}_photo.png", b"raw-png")
    return buffer.getvalue(), media_id, message_id


@pytest.mark.asyncio
async def test_temporary_zip_import_reads_back_temporary_asset_without_session_or_messages(
    db_session: AsyncSession, db_user: User
) -> None:
    assert db_user.id is not None
    storage = FakeMediaStorage()
    uow = create_runtime_write_uow(lambda: db_session)
    archive, source_media_id, source_message_id = _archive(db_user.id)
    now = datetime.now(UTC)

    response = await ImportChatWithMediaUseCase(
        storage,
        uow,
        _ImageTransformer(),
        MediaSettings(),
        audio_sanitizer=MagicMock(spec=AudioSanitizerInterface),
    ).execute_temporary(ImportChatWithMediaUseCaseRequest(user_id=db_user.id, zip_data=archive))

    assets = (
        (await db_session.execute(select(MediaAssetModel).where(MediaAssetModel.owner_user_id == db_user.id)))
        .scalars()
        .all()
    )
    session_count = await db_session.scalar(
        select(func.count()).select_from(ChatSessionModel).where(ChatSessionModel.user_id == db_user.id)
    )
    message_count = await db_session.scalar(
        select(func.count()).select_from(ChatMessageModel).where(ChatMessageModel.user_id == db_user.id)
    )

    assert response.title == "Temporary import"
    assert len(response.messages) == 1
    assert response.messages[0].id is not None
    assert response.messages[0].id != source_message_id
    assert session_count == 0
    assert message_count == 0
    assert len(assets) == 1
    assert assets[0].id != source_media_id
    assert assets[0].state is MediaAssetState.TEMPORARY
    assert assets[0].expires_at is not None
    assert now + timedelta(hours=MediaSettingsDefaults.DEFAULT_UPLOAD_EXPIRATION_HOURS - 1) < assets[0].expires_at
    assert assets[0].expires_at <= now + timedelta(hours=MediaSettingsDefaults.DEFAULT_UPLOAD_EXPIRATION_HOURS + 1)
    assert list(storage.objects.values()) == [b"normalized:raw-png"]
