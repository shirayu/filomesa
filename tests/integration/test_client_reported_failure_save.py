"""The server, not the caller, decides who observed a saved generation failure."""

import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.content_part_operations import parse_content_part
from filomesa.domain.value_objects.generation_record import GenerationFailureSource, GenerationResult
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.infrastructure.database.models import User
from tests.integration.decision_series_support import Env

ERROR_ID = "0191d3a4-0000-7000-8000-000000000001"


def _turn(source: str, *, error_id: str = ERROR_ID) -> list[ChatMessage]:
    question_id = uuid.uuid4()
    return [
        ChatMessage(
            id=question_id, role=MessageRole.USER, parts=[parse_content_part({"type": "text", "text": "question"})]
        ),
        ChatMessage(
            id=uuid.uuid4(),
            role=MessageRole.ASSISTANT,
            parts=[parse_content_part({"type": "text", "text": ""})],
            parent_chat_message_id=question_id,
            generation_result=GenerationResult.model_validate({"failure": {"source": source, "error_id": error_id}}),
        ),
    ]


async def _stored_failure(env: Env, session_id: uuid.UUID, index: int) -> dict[str, object]:
    async with env.uow:
        messages = await env.uow.chat_message_list.list_session_messages(session_id, 0, None, "asc")
    result = messages[index].generation_result
    assert result is not None
    assert result.failure is not None
    return result.failure.model_dump(mode="json")


@pytest.mark.asyncio
@pytest.mark.parametrize("claimed", ["server_observed", "client_reported"])
async def test_saved_failure_is_client_reported_whatever_the_caller_claims(
    db_session: AsyncSession, db_user: User, claimed: str
) -> None:
    env = Env(db_session, db_user)
    first = _turn(claimed)
    created = await env.save(first)
    expected = {"source": "client_reported", "error_id": ERROR_ID, "error_code": None, "phase": None}
    assert await _stored_failure(env, created.session.id, 1) == expected

    added = _turn(claimed)
    added[0].parent_chat_message_id = first[1].id
    await env.save([*first, *added], session_id=created.session.id, revision=created.session.revision)
    assert await _stored_failure(env, created.session.id, 3) == expected


@pytest.mark.asyncio
async def test_replay_keeps_the_stored_source_and_still_rejects_another_failure(
    db_session: AsyncSession, db_user: User
) -> None:
    env = Env(db_session, db_user)
    turn = _turn("client_reported")
    created = await env.save(turn)
    answer_result = turn[1].generation_result
    assert answer_result is not None
    replay = [
        turn[0],
        turn[1].model_copy(
            update={"generation_result": answer_result.with_failure_source(GenerationFailureSource.SERVER_OBSERVED)}
        ),
    ]

    await env.save(replay, session_id=created.session.id, revision=created.session.revision)
    assert (await _stored_failure(env, created.session.id, 1))["source"] == "client_reported"

    other = _turn("client_reported", error_id="0191d3a4-0000-7000-8000-000000000002")[1]
    conflicting = [turn[0], turn[1].model_copy(update={"generation_result": other.generation_result})]
    with pytest.raises(AppException) as raised:
        await env.save(conflicting, session_id=created.session.id, revision=created.session.revision)
    assert raised.value.error_code == ValidationErrorCode.FIELD_INVALID
