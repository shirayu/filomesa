"""Route-level tests for POST /api/sessions/export/temp: response matrix and identity.

Independent-oracle discipline: TOML is parsed back with tomllib and ZIP
members are read back with zipfile, then compared against literal
fixture-defined expected values -- never against values recomputed by the
same serializer/use-case code under test.

401/404/409/422 status/code and the media failure matrix (expiry, storage,
size cap, duplicate dedup, always-skip part types, full ContentPart
preservation) live in test_temporary_chat_export_matrix.py -- split to stay
under the backend-test line-count budget while sharing the same
asset/message/call fixtures from _temporary_chat_export_helpers.py.
"""

import json
import threading
import tomllib
import uuid
import zipfile
from datetime import UTC, datetime
from io import BytesIO

import pytest

from filomesa.domain.entities.user import User
from filomesa.domain.value_objects.content_part import ContentPartType, ImagePart
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.user_setting_enums import ChatExportFormat
from filomesa.presentation.api.chat_export import build_chat_bytes, build_zip_bytes
from filomesa.presentation.dependencies.export_dependencies import get_export_temporary_chat_usecase
from filomesa.presentation.schemas.export import ChatPortableDocument
from filomesa.presentation.schemas.requests.export import ExportTemporaryChatMessage, ExportTemporaryChatRequest
from filomesa.usecase.export.export_temporary_chat import ExportTemporaryChatUseCase
from tests.fakes.media_storage import FakeMediaStorage
from tests.unit.stubs.unit_of_work import StubUnitOfWork

from ._temporary_chat_export_helpers import (
    call_export_temporary_chat,
    image_asset,
    response_body_bytes,
    text_message,
)


@pytest.mark.asyncio
async def test_json_false_returns_document_bytes(sample_user: User) -> None:
    assert sample_user.id is not None
    uow = StubUnitOfWork()
    body = ExportTemporaryChatRequest(session_title="My Chat", messages=[text_message()])

    response = await call_export_temporary_chat(body, user=sample_user, uow=uow, storage=FakeMediaStorage())

    assert response.media_type == "application/json"
    assert "x-chat-export-skipped-media-count" not in response.headers
    assert "content-disposition" not in response.headers
    document = json.loads(response_body_bytes(response))
    assert document["session"]["title"] == "My Chat"
    assert document["session"]["revision"] == 1
    assert document["session"]["user_id"] == str(sample_user.id)
    assert document["workflow_execution_history"] == {"entries": [], "next_cursor": None}
    uow.assert_not_committed()


@pytest.mark.asyncio
async def test_toml_false_returns_toml_document(sample_user: User) -> None:
    assert sample_user.id is not None
    uow = StubUnitOfWork()
    body = ExportTemporaryChatRequest(session_title=None, messages=[text_message()])

    response = await call_export_temporary_chat(
        body, user=sample_user, uow=uow, storage=FakeMediaStorage(), format=ChatExportFormat.TOML
    )

    assert response.media_type == "application/toml"
    assert "x-chat-export-skipped-media-count" not in response.headers
    document = tomllib.loads(response_body_bytes(response).decode("utf-8"))
    assert document["session"]["title"] == "Untitled Chat"
    assert document["session"]["revision"] == 1


@pytest.mark.asyncio
async def test_json_true_returns_zip_with_skip_header(sample_user: User, monkeypatch: pytest.MonkeyPatch) -> None:
    assert sample_user.id is not None
    uow = StubUnitOfWork()
    body = ExportTemporaryChatRequest(session_title=None, messages=[text_message()])
    loop_thread_id = threading.get_ident()
    worker_thread_ids: set[int] = set()

    def serialize_on_worker(document: ChatPortableDocument, export_format: ChatExportFormat) -> bytes:
        worker_thread_ids.add(threading.get_ident())
        return build_chat_bytes(document, export_format)

    def compress_on_worker(entries: list[tuple[str, bytes]]) -> bytes:
        worker_thread_ids.add(threading.get_ident())
        return build_zip_bytes(entries)

    monkeypatch.setattr("filomesa.presentation.api.chat_export_temp.build_chat_bytes", serialize_on_worker)
    monkeypatch.setattr("filomesa.presentation.api.chat_export_temp.build_zip_bytes", compress_on_worker)

    response = await call_export_temporary_chat(
        body,
        user=sample_user,
        uow=uow,
        storage=FakeMediaStorage(),
        format=ChatExportFormat.JSON,
        include_media=True,
    )

    assert response.media_type == "application/zip"
    assert response.headers["x-chat-export-skipped-media-count"] == "0"
    assert worker_thread_ids
    assert loop_thread_id not in worker_thread_ids
    with zipfile.ZipFile(BytesIO(response.body)) as archive:
        assert archive.namelist() == ["chat.json"]


@pytest.mark.asyncio
async def test_toml_true_returns_zip_with_chat_toml_member(sample_user: User) -> None:
    assert sample_user.id is not None
    uow = StubUnitOfWork()
    body = ExportTemporaryChatRequest(session_title=None, messages=[text_message()])

    response = await call_export_temporary_chat(
        body,
        user=sample_user,
        uow=uow,
        storage=FakeMediaStorage(),
        format=ChatExportFormat.TOML,
        include_media=True,
    )

    assert response.media_type == "application/zip"
    with zipfile.ZipFile(BytesIO(response.body)) as archive:
        names = archive.namelist()
        assert "chat.toml" in names
        assert "chat.json" not in names
        document = tomllib.loads(archive.read("chat.toml").decode("utf-8"))
        assert document["messages"][0]["role"] == "user"


@pytest.mark.asyncio
async def test_synthetic_session_and_message_identity_are_stamped(sample_user: User) -> None:
    assert sample_user.id is not None
    uow = StubUnitOfWork()
    message = text_message()
    body = ExportTemporaryChatRequest(session_title="Fixed Title", messages=[message])

    response = await call_export_temporary_chat(body, user=sample_user, uow=uow, storage=FakeMediaStorage())

    document = json.loads(response_body_bytes(response))
    assert document["session"]["title"] == "Fixed Title"
    assert document["session"]["revision"] == 1
    assert document["session"]["user_id"] == str(sample_user.id)
    assert document["messages"][0]["id"] == str(message.id)
    assert document["messages"][0]["session_id"] == document["session"]["id"]
    assert document["messages"][0]["user_id"] == str(sample_user.id)


@pytest.mark.asyncio
async def test_zip_media_member_and_bytes_match_independent_expected(sample_user: User) -> None:
    """ZIP member path/bytes are checked with zipfile against a literal fixture value."""
    assert sample_user.id is not None
    uow = StubUnitOfWork()
    asset = image_asset(sample_user.id)
    await uow.media_asset_command.create(asset)
    storage = FakeMediaStorage()
    expected_bytes = b"fixed-fixture-png-bytes"
    storage.objects[asset.variants[0].storage_key] = expected_bytes
    expected_member = f"media/{asset.id}_photo.png"

    message = ExportTemporaryChatMessage(
        id=uuid.uuid4(),
        parent_chat_message_id=None,
        created_at=datetime.now(UTC),
        role=MessageRole.USER,
        parts=[ImagePart(type=ContentPartType.IMAGE, media_type="image/png", media_asset_id=asset.id)],
    )
    body = ExportTemporaryChatRequest(session_title=None, messages=[message])

    response = await call_export_temporary_chat(body, user=sample_user, uow=uow, storage=storage, include_media=True)

    with zipfile.ZipFile(BytesIO(response.body)) as archive:
        assert expected_member in archive.namelist()
        assert archive.read(expected_member) == expected_bytes
    assert response.headers["x-chat-export-skipped-media-count"] == "0"


@pytest.mark.asyncio
async def test_use_case_never_commits_the_unit_of_work(sample_user: User) -> None:
    assert sample_user.id is not None
    uow = StubUnitOfWork()
    body = ExportTemporaryChatRequest(session_title=None, messages=[text_message()])

    await call_export_temporary_chat(body, user=sample_user, uow=uow, storage=FakeMediaStorage(), include_media=True)

    uow.assert_not_committed()


@pytest.mark.asyncio
async def test_dependency_provider_wires_read_only_unit_of_work() -> None:
    """get_export_temporary_chat_usecase must produce a usable ExportTemporaryChatUseCase."""
    uow = StubUnitOfWork()
    storage = FakeMediaStorage()

    usecase = get_export_temporary_chat_usecase(storage=storage, uow=uow)

    assert isinstance(usecase, ExportTemporaryChatUseCase)
