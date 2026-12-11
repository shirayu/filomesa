"""Decision series portable round-trip: export, temporary export, import, and appended pairs."""

import json
import tomllib
import uuid
import zipfile
from datetime import UTC, datetime
from io import BytesIO
from typing import Any
from unittest.mock import MagicMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.services.audio_sanitizer import AudioSanitizerInterface
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.domain.value_objects.user_setting_enums import ChatExportFormat
from filomesa.infrastructure.database.models import User
from filomesa.presentation.api.chat_export import build_chat_bytes
from filomesa.presentation.export_archive import write_whole_account_session
from filomesa.presentation.mappers import build_chat_message_response_list, build_chat_session_response
from filomesa.presentation.schemas.export import ChatPortableDocument, ExportInfo
from filomesa.presentation.schemas.responses.workflow import ListWorkflowExecutionLogsResponse
from filomesa.usecase.export.export_chat_with_media import ExportChatWithMediaUseCase, ExportChatWithMediaUseCaseRequest
from filomesa.usecase.export.export_temporary_chat import ExportTemporaryChatUseCase, ExportTemporaryChatUseCaseRequest
from filomesa.usecase.export.import_chat_with_media import ImportChatWithMediaUseCase, ImportChatWithMediaUseCaseRequest
from tests.integration.decision_series_support import (
    IDS,
    NAME_BY_TOKENS,
    Env,
    NoImages,
    edges_by_label,
    input_message,
    label_of,
    output_message,
)


@pytest.fixture
def env(db_session: AsyncSession, db_user: User) -> Env:
    return Env(db_session, db_user)


_FORMATS = [ChatExportFormat.JSON, ChatExportFormat.TOML]


def _read_document(chat_bytes: bytes, export_format: ChatExportFormat) -> dict[str, Any]:
    return json.loads(chat_bytes) if export_format is ChatExportFormat.JSON else tomllib.loads(chat_bytes.decode())


def _document_edges(document: dict[str, Any]) -> dict[str, str | None]:
    """Parent relations by label read straight from a portable document's raw fields."""

    def doc_label(message: dict[str, Any]) -> str:
        part = message["parts"][0]
        return part["state"] if part["type"] == "decision_input" else NAME_BY_TOKENS[part["usage"]["output_tokens"]]

    label_by_id = {message["id"]: doc_label(message) for message in document["messages"]}
    return {doc_label(m): label_by_id.get(m.get("parent_chat_message_id")) for m in document["messages"]}


async def _export_document(env: Env, session_id: uuid.UUID, export_format: ChatExportFormat) -> tuple[str, bytes]:
    export = await ExportChatWithMediaUseCase(env.storage, env.uow).execute(
        ExportChatWithMediaUseCaseRequest(session_id=session_id, user_id=env.user_id, max_media_total_bytes=1_000_000)
    )
    entries = await write_whole_account_session(session_id=session_id, format=export_format, result=export)
    name, chat_bytes = entries[0]
    return name.split("/")[-1], chat_bytes


async def _import_document(env: Env, chat_name: str, chat_bytes: bytes) -> Any:
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(chat_name, chat_bytes)
    return await ImportChatWithMediaUseCase(
        env.storage, env.uow, NoImages(), MediaSettings(), audio_sanitizer=MagicMock(spec=AudioSanitizerInterface)
    ).execute(ImportChatWithMediaUseCaseRequest(user_id=env.user_id, zip_data=buffer.getvalue()))


_TAIL_WITH_SIBLINGS: dict[str, str | None] = {
    "in1": None,
    "out1": "in1",
    "in2": "out1",
    "out2": "in2",
    "out3": "in2",
    "in3": "in1",
}


async def _save_tail_with_siblings(env: Env) -> Any:
    return await env.save(
        [
            input_message("in1"),
            output_message("out1", "in1"),
            input_message("in2", "out1"),
            output_message("out2", "in2"),
            output_message("out3", "in2"),
            input_message("in3", "in1"),
        ]
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("export_format", _FORMATS)
async def test_input_only_tail_and_sibling_results_round_trip_through_portable_documents(
    env: Env, export_format: ChatExportFormat
) -> None:
    saved = await _save_tail_with_siblings(env)
    assert await env.edges(saved.session.id) == _TAIL_WITH_SIBLINGS

    chat_name, chat_bytes = await _export_document(env, saved.session.id, export_format)
    document = _read_document(chat_bytes, export_format)
    assert {m["id"]: m.get("parent_chat_message_id") for m in document["messages"]} == {
        str(IDS[name]): None if parent is None else str(IDS[parent]) for name, parent in _TAIL_WITH_SIBLINGS.items()
    }
    assert _document_edges(document) == _TAIL_WITH_SIBLINGS

    imported = await _import_document(env, chat_name, chat_bytes)

    assert edges_by_label(imported.saved_messages) == _TAIL_WITH_SIBLINGS
    assert await env.edges(imported.session.id) == _TAIL_WITH_SIBLINGS


@pytest.mark.asyncio
@pytest.mark.parametrize("export_format", _FORMATS)
async def test_pair_appended_after_deleted_result_round_trips(env: Env, export_format: ChatExportFormat) -> None:
    saved = await env.save([input_message("in1"), output_message("out1", "in1")])
    session_id = saved.session.id
    await env.delete(session_id, "out1")
    tail = [message for message in saved.saved_messages if message.id == IDS["in1"]]
    await env.save(
        [*tail, input_message("in2", "in1"), output_message("out2", "in2")], session_id, await env.revision(session_id)
    )
    expected = {"in1": None, "in2": "in1", "out2": "in2"}
    assert await env.edges(session_id) == expected

    chat_name, chat_bytes = await _export_document(env, session_id, export_format)
    assert _document_edges(_read_document(chat_bytes, export_format)) == expected

    imported = await _import_document(env, chat_name, chat_bytes)
    assert await env.edges(imported.session.id) == expected


@pytest.mark.asyncio
@pytest.mark.parametrize("export_format", _FORMATS)
async def test_pair_appended_after_imported_input_only_tail_references_the_tail(
    env: Env, export_format: ChatExportFormat
) -> None:
    saved = await _save_tail_with_siblings(env)
    chat_name, chat_bytes = await _export_document(env, saved.session.id, export_format)
    imported = await _import_document(env, chat_name, chat_bytes)
    session_id = imported.session.id
    tail_id = next(m.id for m in imported.saved_messages if label_of(m) == "in3")
    new_input = input_message("in4").model_copy(update={"parent_chat_message_id": tail_id})
    new_output = output_message("out4", "in4")

    await env.save([*imported.saved_messages, new_input, new_output], session_id, await env.revision(session_id))

    expected = {**_TAIL_WITH_SIBLINGS, "in4": "in3", "out4": "in4"}
    assert await env.edges(session_id) == expected
    _, exported_bytes = await _export_document(env, session_id, export_format)
    assert _document_edges(_read_document(exported_bytes, export_format)) == expected


@pytest.mark.asyncio
@pytest.mark.parametrize("export_format", _FORMATS)
async def test_temporary_chat_export_with_consecutive_inputs_is_importable(
    env: Env, export_format: ChatExportFormat
) -> None:
    now = datetime.now(UTC)
    messages = [
        message.model_copy(update={"created_at": now})
        for message in (
            input_message("in1"),
            input_message("in2", "in1"),
            output_message("out2", "in2"),
            output_message("out3", "in2"),
            input_message("in3", "out2"),
        )
    ]
    result = await ExportTemporaryChatUseCase(env.storage, env.uow).execute(
        ExportTemporaryChatUseCaseRequest(
            user_id=env.user_id, session_title="Temp", messages=messages, include_media=False, max_media_total_bytes=0
        )
    )
    document = ChatPortableDocument(
        export_info=ExportInfo(exported_at=result.exported_at),
        session=build_chat_session_response(result.session),
        messages=await build_chat_message_response_list(result.messages, result.media_part_metadata),
        total_count=len(result.messages),
        workflow_execution_history=ListWorkflowExecutionLogsResponse(entries=[], next_cursor=None),
    )
    chat_bytes = build_chat_bytes(document, export_format)
    expected = {"in1": None, "in2": "in1", "out2": "in2", "out3": "in2", "in3": "out2"}
    assert _document_edges(_read_document(chat_bytes, export_format)) == expected

    chat_name = "chat.json" if export_format is ChatExportFormat.JSON else "chat.toml"
    imported = await _import_document(env, chat_name, chat_bytes)

    assert await env.edges(imported.session.id) == expected
