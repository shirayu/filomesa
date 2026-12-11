"""Decision series acceptance through real persistence: save and mutation callers reject and preserve state."""

import json
import uuid
import zipfile
from datetime import UTC, datetime
from io import BytesIO
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.audio_sanitizer import AudioSanitizerInterface
from filomesa.domain.services.image_transformer import ImageTransformerInterface, TransformedImageVariant
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.identifiers import SessionRevision
from filomesa.domain.value_objects.media_asset import ImageProperties, MediaVariantKind
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.infrastructure.database.models import User
from filomesa.usecase.chat.continuation_message_persistence import persist_continuation_message
from filomesa.usecase.chat.continuation_preparation import prepare_provider_messages
from filomesa.usecase.chat.continue_assistant_message_contract import ContinueAssistantMessageUseCaseRequest
from filomesa.usecase.chat.send_chat_message_persistence import (
    persist_assistant_message,
    persist_user_message_if_not_exists,
)
from filomesa.usecase.export.import_chat_with_media import ImportChatWithMediaUseCase, ImportChatWithMediaUseCaseRequest
from tests.fakes.media_storage import FakeMediaStorage
from tests.integration.decision_series_support import (
    DECISION_INPUT_PART,
    DECISION_OUTPUT_PART,
    IDS,
    Env,
    NoImages,
    decision_message,
    input_message,
    output_message,
)
from tests.unit.stubs.message_factory import make_text_message


@pytest.fixture
def env(db_session: AsyncSession, db_user: User) -> Env:
    return Env(db_session, db_user)


@pytest.mark.asyncio
async def test_mixed_batch_for_a_new_session_is_rejected_without_a_session(env: Env) -> None:
    with pytest.raises(AppException):
        await env.save([input_message("in1"), make_text_message(MessageRole.USER, "hello")])
    async with env.uow:
        assert await env.uow.chat_session_list_query.count_user_sessions(env.user_id) == 0


@pytest.mark.asyncio
async def test_normal_payload_cannot_bypass_a_persisted_decision_sibling(env: Env) -> None:
    saved = await env.save([input_message("in1"), output_message("out1", "in1")])
    session_id = saved.session.id
    before = await env.graph(session_id)
    revision = await env.revision(session_id)
    owned = await env.owned_state()

    with pytest.raises(AppException):
        await env.save([make_text_message(MessageRole.USER, "hello")], session_id, revision)

    assert await env.graph(session_id) == before
    assert await env.revision(session_id) == revision
    assert await env.owned_state() == owned


@pytest.mark.asyncio
async def test_result_with_mismatching_input_is_rejected_and_state_is_unchanged(env: Env) -> None:
    saved = await env.save([input_message("in1"), output_message("out1", "in1")])
    session_id = saved.session.id
    before = await env.graph(session_id)
    revision = await env.revision(session_id)
    owned = await env.owned_state()
    other_model = {**DECISION_OUTPUT_PART, "model": "llama/other"}

    with pytest.raises(AppException):
        await env.save(
            [
                *saved.saved_messages,
                input_message("in2", "out1"),
                decision_message("out2", MessageRole.ASSISTANT, other_model, "in2"),
            ],
            session_id,
            revision,
        )

    assert await env.graph(session_id) == before
    assert await env.revision(session_id) == revision
    assert await env.owned_state() == owned


@pytest.mark.asyncio
async def test_new_pair_after_deleted_result_references_the_original_tail(env: Env) -> None:
    saved = await env.save([input_message("in1"), output_message("out1", "in1")])
    session_id = saved.session.id
    await env.delete(session_id, "out1")
    assert await env.graph(session_id) == {IDS["in1"]: None}

    tail = [message for message in saved.saved_messages if message.id == IDS["in1"]]
    await env.save(
        [*tail, input_message("in2", "in1"), output_message("out2", "in2")], session_id, await env.revision(session_id)
    )

    assert await env.graph(session_id) == {IDS["in1"]: None, IDS["in2"]: IDS["in1"], IDS["out2"]: IDS["in2"]}


@pytest.mark.asyncio
async def test_send_and_generation_callers_reject_decision_sessions(env: Env) -> None:
    saved = await env.save([input_message("in1")])
    session_id = saved.session.id
    before = await env.graph(session_id)
    revision = await env.revision(session_id)
    owned = await env.owned_state()
    new_message = make_text_message(MessageRole.USER, "hello", session_id=session_id, user_id=env.user_id)
    assert new_message.id is not None
    # Regenerate/retry of the stored Decision input reaches the same guard with an existing message id.
    replay = input_message("in1").model_copy(update={"session_id": session_id, "user_id": env.user_id})

    for candidate in (new_message, replay):
        assert candidate.id is not None
        with pytest.raises(AppException):
            await persist_user_message_if_not_exists(
                uow=env.uow,
                user_message=candidate,
                session_id=session_id,
                user_id=env.user_id,
                message_id=candidate.id,
                expected_revision=revision,
            )

    assert await env.graph(session_id) == before
    assert await env.revision(session_id) == revision
    assert await env.owned_state() == owned


def _continue_request(
    env: Env, session_id: uuid.UUID, revision: SessionRevision
) -> ContinueAssistantMessageUseCaseRequest:
    return ContinueAssistantMessageUseCaseRequest(
        session_id=session_id,
        source_message_id=IDS["out1"],
        assistant_message_id=uuid.uuid4(),
        user_id=env.user_id,
        model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
        params=ChatParams(),
        expected_revision=revision,
        chat_prompt_config=None,
    )


@pytest.mark.asyncio
async def test_assistant_and_continuation_persistence_reject_normal_content_in_a_decision_session(env: Env) -> None:
    saved = await env.save([input_message("in1"), output_message("out1", "in1")])
    session_id = saved.session.id
    revision = await env.revision(session_id)
    before = await env.graph(session_id)
    owned = await env.owned_state()
    source = next(message for message in saved.saved_messages if message.id == IDS["out1"])

    with pytest.raises(AppException) as assistant_error:
        await persist_assistant_message(
            uow=env.uow,
            session_id=session_id,
            user_id=env.user_id,
            message_id=uuid.uuid4(),
            parent_message_id=IDS["in1"],
            full_content="plain answer",
            reasoning_content="",
            generation_request=None,
            generation_result=None,
            generation_telemetry=None,
            expected_revision=revision,
        )
    with pytest.raises(AppException) as continuation_error:
        await persist_continuation_message(
            uow=env.uow,
            request=_continue_request(env, session_id, revision),
            source_message=source,
            full_content="plain continuation",
            reasoning_content="",
            generation_request=None,
            generation_result=None,
            generation_telemetry=None,
            delete_source_after_continue=False,
        )

    assert assistant_error.value.error_code == continuation_error.value.error_code
    assert await env.graph(session_id) == before
    assert await env.revision(session_id) == revision
    assert await env.owned_state() == owned


@pytest.mark.asyncio
async def test_continue_preparation_rejects_decision_history_before_inference(env: Env) -> None:
    saved = await env.save([input_message("in1"), output_message("out1", "in1")])
    session_id = saved.session.id
    revision = await env.revision(session_id)

    with pytest.raises(AppException) as error:
        await prepare_provider_messages(
            uow=env.uow,
            storage=env.storage,
            media_settings=MediaSettings(),
            request=_continue_request(env, session_id, revision),
            chat_prompt_config=None,
        )

    assert error.value.message == "Decision content cannot be used for normal chat generation"
    assert await env.revision(session_id) == revision


@pytest.mark.asyncio
async def test_invalid_zip_import_writes_no_media_or_session(env: Env) -> None:
    now = datetime.now(UTC).isoformat()
    session_id = uuid.uuid4()
    owned = await env.owned_state()
    payload = {
        "export_info": {"exported_at": now, "format_version": "5.0"},
        "session": {"id": str(session_id), "user_id": str(env.user_id), "title": "t", "revision": 1},
        "messages": [
            {"id": str(uuid.uuid4()), "role": "user", "parts": [{"type": "text", "text": "hi"}]},
            {"id": str(uuid.uuid4()), "role": "user", "parts": [DECISION_INPUT_PART]},
        ],
    }
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("chat.json", json.dumps(payload))

    with pytest.raises(AppException):
        await ImportChatWithMediaUseCase(
            env.storage, env.uow, NoImages(), MediaSettings(), audio_sanitizer=MagicMock(spec=AudioSanitizerInterface)
        ).execute(ImportChatWithMediaUseCaseRequest(user_id=env.user_id, zip_data=buffer.getvalue()))

    async with env.uow:
        assert await env.uow.chat_session_list_query.count_user_sessions(env.user_id) == 0
    assert env.storage.objects == {}
    assert await env.owned_state() == owned


@pytest.mark.asyncio
async def test_cyclic_decision_archive_with_media_is_rejected_before_storage_write(
    env: Env, monkeypatch: pytest.MonkeyPatch
) -> None:
    now = datetime.now(UTC).isoformat()
    session_id = uuid.uuid4()
    input_id = uuid.uuid4()
    output_id = uuid.uuid4()
    asset_id = uuid.uuid4()
    image_path = f"media/{asset_id}_photo.png"
    owned = await env.owned_state()
    storage = FakeMediaStorage()
    storage_put = AsyncMock(wraps=storage.put)

    class OneImage(ImageTransformerInterface):
        async def transform(self, raw_data: bytes) -> tuple[TransformedImageVariant, ...]:
            return (
                TransformedImageVariant(
                    kind=MediaVariantKind.ORIGINAL,
                    data=raw_data,
                    content_type="image/avif",
                    extension="avif",
                    properties=ImageProperties(width=1, height=1),
                ),
            )

        def close(self) -> None:
            return None

    monkeypatch.setattr(storage, "put", storage_put)
    payload = {
        "export_info": {"exported_at": now, "format_version": "5.0"},
        "session": {"id": str(session_id), "user_id": str(env.user_id), "title": "t", "revision": 1},
        "messages": [
            {
                "id": str(input_id),
                "role": "user",
                "parent_chat_message_id": str(output_id),
                "parts": [
                    {**DECISION_INPUT_PART, "state": "input"},
                    {
                        "type": "image",
                        "media_type": "image/png",
                        "media_asset_id": str(asset_id),
                        "export_relative_path": image_path,
                        "filename": "photo.png",
                    },
                ],
            },
            {
                "id": str(output_id),
                "role": "assistant",
                "parent_chat_message_id": str(input_id),
                "parts": [DECISION_OUTPUT_PART],
            },
        ],
    }
    buffer = BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("chat.json", json.dumps(payload))
        archive.writestr(image_path, b"image-bytes")

    with pytest.raises(AppException):
        await ImportChatWithMediaUseCase(
            storage, env.uow, OneImage(), MediaSettings(), audio_sanitizer=MagicMock(spec=AudioSanitizerInterface)
        ).execute(ImportChatWithMediaUseCaseRequest(user_id=env.user_id, zip_data=buffer.getvalue()))

    storage_put.assert_not_awaited()
    assert storage.objects == {}
    assert await env.owned_state() == owned
    async with env.uow:
        assert await env.uow.chat_session_list_query.count_user_sessions(env.user_id) == 0
