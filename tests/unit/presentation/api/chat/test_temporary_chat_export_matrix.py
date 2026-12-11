"""Route-level tests for POST /api/sessions/export/temp: error status and media failure matrix.

Independent-oracle discipline: ZIP members are read back with zipfile and
compared against literal fixture-defined expected values -- never against
values recomputed by the same serializer/use-case code under test.

Response matrix, synthetic identity, and read-only assertions live in
test_temporary_chat_export.py -- split to stay under the backend-test
line-count budget while sharing the same asset/message/call fixtures from
_temporary_chat_export_helpers.py.
"""

import json
import uuid
import zipfile
from datetime import UTC, datetime, timedelta
from io import BytesIO

import pytest

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import MediaErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.content_part import (
    ContentPart,
    ContentPartType,
    ImagePart,
    InputAudioPart,
    OutputAudioPart,
    ReasoningPart,
    TextAttachmentPart,
    TextPart,
    UnknownPart,
)
from filomesa.domain.value_objects.media_asset import MediaAssetState
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.user_setting_enums import ChatExportFormat
from filomesa.presentation.api.chat_export_temp import export_temporary_chat
from filomesa.presentation.dependencies.export_dependencies import get_export_temporary_chat_usecase
from filomesa.presentation.schemas.requests.export import ExportTemporaryChatMessage, ExportTemporaryChatRequest
from tests.fakes.media_storage import FakeMediaStorage
from tests.settings_factory import make_test_settings
from tests.unit.stubs.unit_of_work import StubUnitOfWork

from ._temporary_chat_export_helpers import audio_asset, call_export_temporary_chat, image_asset, response_body_bytes


@pytest.mark.asyncio
async def test_owner_mismatch_returns_404_upload_not_found(sample_user: User) -> None:
    assert sample_user.id is not None
    uow = StubUnitOfWork()
    other_asset = image_asset(uuid.uuid4())
    await uow.media_asset_command.create(other_asset)
    message = ExportTemporaryChatMessage(
        id=uuid.uuid4(),
        parent_chat_message_id=None,
        created_at=datetime.now(UTC),
        role=MessageRole.USER,
        parts=[ImagePart(type=ContentPartType.IMAGE, media_type="image/png", media_asset_id=other_asset.id)],
    )
    body = ExportTemporaryChatRequest(session_title=None, messages=[message])

    with pytest.raises(AppException) as exc_info:
        await call_export_temporary_chat(body, user=sample_user, uow=uow, storage=FakeMediaStorage())
    assert exc_info.value.error_code == MediaErrorCode.UPLOAD_NOT_FOUND


@pytest.mark.asyncio
async def test_deleting_asset_returns_409_media_integrity_error(sample_user: User) -> None:
    assert sample_user.id is not None
    uow = StubUnitOfWork()
    asset = image_asset(sample_user.id)
    asset.claim_deletion()
    await uow.media_asset_command.create(asset)
    message = ExportTemporaryChatMessage(
        id=uuid.uuid4(),
        parent_chat_message_id=None,
        created_at=datetime.now(UTC),
        role=MessageRole.USER,
        parts=[ImagePart(type=ContentPartType.IMAGE, media_type="image/png", media_asset_id=asset.id)],
    )
    body = ExportTemporaryChatRequest(session_title=None, messages=[message])

    with pytest.raises(AppException) as exc_info:
        await call_export_temporary_chat(
            body, user=sample_user, uow=uow, storage=FakeMediaStorage(), include_media=True
        )
    assert exc_info.value.error_code == MediaErrorCode.MEDIA_INTEGRITY_ERROR


@pytest.mark.asyncio
async def test_part_asset_mismatch_returns_422_invalid_purpose(sample_user: User) -> None:
    assert sample_user.id is not None
    uow = StubUnitOfWork()
    mismatched_audio_asset = audio_asset(sample_user.id)
    await uow.media_asset_command.create(mismatched_audio_asset)
    message = ExportTemporaryChatMessage(
        id=uuid.uuid4(),
        parent_chat_message_id=None,
        created_at=datetime.now(UTC),
        role=MessageRole.USER,
        parts=[ImagePart(type=ContentPartType.IMAGE, media_type="image/png", media_asset_id=mismatched_audio_asset.id)],
    )
    body = ExportTemporaryChatRequest(session_title=None, messages=[message])

    with pytest.raises(AppException) as exc_info:
        await call_export_temporary_chat(body, user=sample_user, uow=uow, storage=FakeMediaStorage())
    assert exc_info.value.error_code == MediaErrorCode.INVALID_PURPOSE


@pytest.mark.asyncio
async def test_expired_temporary_asset_is_skipped_not_fatal(sample_user: User) -> None:
    assert sample_user.id is not None
    uow = StubUnitOfWork()
    now = datetime(2024, 6, 1, tzinfo=UTC)
    uow.freeze_database_clock(now)
    expired_asset = image_asset(sample_user.id, state=MediaAssetState.TEMPORARY, expires_at=now - timedelta(seconds=1))
    await uow.media_asset_command.create(expired_asset)
    message = ExportTemporaryChatMessage(
        id=uuid.uuid4(),
        parent_chat_message_id=None,
        created_at=datetime.now(UTC),
        role=MessageRole.USER,
        parts=[ImagePart(type=ContentPartType.IMAGE, media_type="image/png", media_asset_id=expired_asset.id)],
    )
    body = ExportTemporaryChatRequest(session_title=None, messages=[message])

    response = await call_export_temporary_chat(
        body, user=sample_user, uow=uow, storage=FakeMediaStorage(), include_media=True
    )

    assert response.headers["x-chat-export-skipped-media-count"] == "1"
    with zipfile.ZipFile(BytesIO(response.body)) as archive:
        assert archive.namelist() == ["chat.json"]


@pytest.mark.asyncio
async def test_storage_missing_is_skipped_not_fatal(sample_user: User) -> None:
    assert sample_user.id is not None
    uow = StubUnitOfWork()
    asset = image_asset(sample_user.id)
    await uow.media_asset_command.create(asset)
    message = ExportTemporaryChatMessage(
        id=uuid.uuid4(),
        parent_chat_message_id=None,
        created_at=datetime.now(UTC),
        role=MessageRole.USER,
        parts=[ImagePart(type=ContentPartType.IMAGE, media_type="image/png", media_asset_id=asset.id)],
    )
    body = ExportTemporaryChatRequest(session_title=None, messages=[message])

    response = await call_export_temporary_chat(
        body, user=sample_user, uow=uow, storage=FakeMediaStorage(), include_media=True
    )

    assert response.headers["x-chat-export-skipped-media-count"] == "1"


@pytest.mark.asyncio
async def test_size_cap_skips_overflowing_asset(sample_user: User) -> None:
    assert sample_user.id is not None
    uow = StubUnitOfWork()
    asset = image_asset(sample_user.id)
    await uow.media_asset_command.create(asset)
    storage = FakeMediaStorage()
    storage.objects[asset.variants[0].storage_key] = b"x" * 999
    message = ExportTemporaryChatMessage(
        id=uuid.uuid4(),
        parent_chat_message_id=None,
        created_at=datetime.now(UTC),
        role=MessageRole.USER,
        parts=[ImagePart(type=ContentPartType.IMAGE, media_type="image/png", media_asset_id=asset.id)],
    )
    body = ExportTemporaryChatRequest(session_title=None, messages=[message])
    settings = make_test_settings()
    settings.export = settings.export.model_copy(update={"zip_max_media_total_bytes": 10})

    usecase = get_export_temporary_chat_usecase(storage=storage, uow=uow)
    response = await export_temporary_chat(
        body=body,
        format=ChatExportFormat.JSON,
        include_media=True,
        current_user=sample_user,
        usecase=usecase,
        settings=settings,
    )

    assert response.headers["x-chat-export-skipped-media-count"] == "1"
    with zipfile.ZipFile(BytesIO(response.body)) as archive:
        assert archive.namelist() == ["chat.json"]


@pytest.mark.asyncio
async def test_duplicate_asset_reference_produces_one_member_and_zero_extra_skip(sample_user: User) -> None:
    assert sample_user.id is not None
    uow = StubUnitOfWork()
    asset = image_asset(sample_user.id)
    await uow.media_asset_command.create(asset)
    storage = FakeMediaStorage()
    storage.objects[asset.variants[0].storage_key] = b"data"
    message = ExportTemporaryChatMessage(
        id=uuid.uuid4(),
        parent_chat_message_id=None,
        created_at=datetime.now(UTC),
        role=MessageRole.USER,
        parts=[
            ImagePart(type=ContentPartType.IMAGE, media_type="image/png", media_asset_id=asset.id),
            ImagePart(type=ContentPartType.IMAGE, media_type="image/png", media_asset_id=asset.id),
        ],
    )
    body = ExportTemporaryChatRequest(session_title=None, messages=[message])

    response = await call_export_temporary_chat(body, user=sample_user, uow=uow, storage=storage, include_media=True)

    assert response.headers["x-chat-export-skipped-media-count"] == "0"
    with zipfile.ZipFile(BytesIO(response.body)) as archive:
        media_members = [name for name in archive.namelist() if name.startswith("media/")]
        assert len(media_members) == 1


@pytest.mark.asyncio
async def test_output_audio_part_always_skips_under_include_media_true(sample_user: User) -> None:
    assert sample_user.id is not None
    uow = StubUnitOfWork()
    output_asset = audio_asset(sample_user.id)
    await uow.media_asset_command.create(output_asset)
    message = ExportTemporaryChatMessage(
        id=uuid.uuid4(),
        parent_chat_message_id=None,
        created_at=datetime.now(UTC),
        role=MessageRole.ASSISTANT,
        parts=[
            OutputAudioPart(type=ContentPartType.OUTPUT_AUDIO, media_asset_id=output_asset.id, media_type="audio/wav")
        ],
    )
    body = ExportTemporaryChatRequest(session_title=None, messages=[message])

    response = await call_export_temporary_chat(
        body, user=sample_user, uow=uow, storage=FakeMediaStorage(), include_media=True
    )

    assert response.headers["x-chat-export-skipped-media-count"] == "1"
    with zipfile.ZipFile(BytesIO(response.body)) as archive:
        assert not any(name.startswith("media/") for name in archive.namelist())
        document = json.loads(archive.read("chat.json"))
        assert document["messages"][0]["parts"][0]["type"] == "output_audio"


@pytest.mark.asyncio
async def test_output_audio_part_no_skip_under_include_media_false(sample_user: User) -> None:
    assert sample_user.id is not None
    uow = StubUnitOfWork()
    output_asset = audio_asset(sample_user.id)
    await uow.media_asset_command.create(output_asset)
    message = ExportTemporaryChatMessage(
        id=uuid.uuid4(),
        parent_chat_message_id=None,
        created_at=datetime.now(UTC),
        role=MessageRole.ASSISTANT,
        parts=[
            OutputAudioPart(type=ContentPartType.OUTPUT_AUDIO, media_asset_id=output_asset.id, media_type="audio/wav")
        ],
    )
    body = ExportTemporaryChatRequest(session_title=None, messages=[message])

    response = await call_export_temporary_chat(
        body, user=sample_user, uow=uow, storage=FakeMediaStorage(), include_media=False
    )

    assert "x-chat-export-skipped-media-count" not in response.headers


@pytest.mark.asyncio
async def test_full_content_part_set_is_preserved_in_document(sample_user: User) -> None:
    assert sample_user.id is not None
    uow = StubUnitOfWork()
    user_image_asset = image_asset(sample_user.id)
    user_audio_asset = audio_asset(sample_user.id)
    await uow.media_asset_command.create(user_image_asset)
    await uow.media_asset_command.create(user_audio_asset)

    unknown_part: ContentPart = UnknownPart(type="future_part", extra="kept")  # pyright: ignore[reportCallIssue]  # UnknownPart allows extra fields at runtime (ConfigDict(extra="allow")); pyright's generated __init__ does not model them.
    user_message = ExportTemporaryChatMessage(
        id=uuid.uuid4(),
        parent_chat_message_id=None,
        created_at=datetime.now(UTC),
        role=MessageRole.USER,
        parts=[
            TextPart(type=ContentPartType.TEXT, text="hi"),
            TextAttachmentPart(type=ContentPartType.TEXT_ATTACHMENT, filename="a.txt", text="body"),
            ImagePart(type=ContentPartType.IMAGE, media_type="image/png", media_asset_id=user_image_asset.id),
            InputAudioPart(
                type=ContentPartType.INPUT_AUDIO,
                media_asset_id=user_audio_asset.id,
                media_type="audio/wav",
                format="wav",
            ),
            unknown_part,
        ],
    )
    assistant_message = ExportTemporaryChatMessage(
        id=uuid.uuid4(),
        parent_chat_message_id=user_message.id,
        created_at=datetime.now(UTC),
        role=MessageRole.ASSISTANT,
        parts=[
            ReasoningPart(type=ContentPartType.REASONING, thinking="thinking..."),
            OutputAudioPart(
                type=ContentPartType.OUTPUT_AUDIO, media_asset_id=user_audio_asset.id, media_type="audio/wav"
            ),
        ],
    )
    body = ExportTemporaryChatRequest(session_title=None, messages=[user_message, assistant_message])

    response = await call_export_temporary_chat(body, user=sample_user, uow=uow, storage=FakeMediaStorage())

    document = json.loads(response_body_bytes(response))
    user_part_types = [part["type"] for part in document["messages"][0]["parts"]]
    assistant_part_types = [part["type"] for part in document["messages"][1]["parts"]]
    assert user_part_types == ["text", "text_attachment", "image", "input_audio", "future_part"]
    assert assistant_part_types == ["reasoning", "output_audio"]
