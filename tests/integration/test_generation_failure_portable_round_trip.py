"""A generation failure survives save, export, and import of a real session."""

import json
import tomllib
import uuid
import zipfile
from io import BytesIO
from unittest.mock import MagicMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.services.audio_sanitizer import AudioSanitizerInterface
from filomesa.domain.value_objects.content_part import TextPart
from filomesa.domain.value_objects.content_part_operations import parse_content_part
from filomesa.domain.value_objects.generation_record import GenerationResult
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.domain.value_objects.user_setting_enums import ChatExportFormat
from filomesa.infrastructure.database.models import User
from filomesa.presentation.export_archive import write_whole_account_session
from filomesa.usecase.export.export_chat_with_media import ExportChatWithMediaUseCase, ExportChatWithMediaUseCaseRequest
from filomesa.usecase.export.import_chat_with_media import ImportChatWithMediaUseCase, ImportChatWithMediaUseCaseRequest
from tests.integration.decision_series_support import Env, NoImages

FAILURE = {
    "source": "client_reported",
    "error_id": "0191d3a4-0000-7000-8000-000000000001",
    "error_code": "error.externalApi.openaiStreamInterrupted",
    "phase": "provider_load_eof",
}


@pytest.mark.asyncio
@pytest.mark.parametrize("answer", ["partial", ""])
@pytest.mark.parametrize("export_format", [ChatExportFormat.JSON, ChatExportFormat.TOML])
async def test_failure_round_trips_through_a_portable_document(
    db_session: AsyncSession, db_user: User, export_format: ChatExportFormat, answer: str
) -> None:
    env = Env(db_session, db_user)
    question_id = uuid.uuid4()
    saved = await env.save(
        [
            ChatMessage(
                id=question_id, role=MessageRole.USER, parts=[parse_content_part({"type": "text", "text": "question"})]
            ),
            ChatMessage(
                id=uuid.uuid4(),
                role=MessageRole.ASSISTANT,
                parts=[parse_content_part({"type": "text", "text": answer})],
                parent_chat_message_id=question_id,
                generation_result=GenerationResult.model_validate({"failure": FAILURE}),
            ),
        ]
    )
    exported = await ExportChatWithMediaUseCase(env.storage, env.uow).execute(
        ExportChatWithMediaUseCaseRequest(
            session_id=saved.session.id, user_id=env.user_id, max_media_total_bytes=1_000_000
        )
    )
    entries = await write_whole_account_session(session_id=saved.session.id, format=export_format, result=exported)
    name, chat_bytes = entries[0]
    document = json.loads(chat_bytes) if export_format is ChatExportFormat.JSON else tomllib.loads(chat_bytes.decode())
    assert document["messages"][1]["generation_result"]["failure"] == FAILURE

    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        # An archive can claim any observer; the import must still attribute the failure to the client.
        archive.writestr(name.split("/")[-1], chat_bytes.replace(b"client_reported", b"server_observed"))
    imported = await ImportChatWithMediaUseCase(
        env.storage, env.uow, NoImages(), MediaSettings(), audio_sanitizer=MagicMock(spec=AudioSanitizerInterface)
    ).execute(ImportChatWithMediaUseCaseRequest(user_id=env.user_id, zip_data=buffer.getvalue()))

    async with env.uow:
        messages = await env.uow.chat_message_list.list_session_messages(imported.session.id, 0, None, "asc")
    assert [part.text for part in messages[1].parts if isinstance(part, TextPart)] == [answer]
    result = messages[1].generation_result
    assert result is not None
    assert result.failure is not None
    assert result.failure.model_dump(mode="json") == FAILURE
