"""Decision parts persist through the existing JSONB parts column."""

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.entities.chat_message import ChatMessage as DomainChatMessage
from filomesa.domain.value_objects.content_part_operations import parse_content_part
from filomesa.domain.value_objects.message_role import MessageRole as DomainMessageRole
from filomesa.infrastructure.database.repositories.chat_message import ChatMessageRepositoryImpl
from filomesa.infrastructure.database.repositories.chat_session import ChatSessionRepositoryImpl
from tests.integration.conftest import build_test_session, create_test_user


@pytest.mark.asyncio
async def test_decision_pair_round_trips_through_jsonb_parts_with_search_text(db_session: AsyncSession) -> None:
    """Decision parts persist in the existing JSONB parts column and read back as the same typed parts."""
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)
    user_id = await create_test_user(db_session)
    session_id = uuid.uuid4()
    now = datetime.now(UTC)
    await session_repo.create_session(
        build_test_session(session_id, user_id, title="Decision", created_at=now, last_activity=now)
    )
    request_part = parse_content_part(
        {
            "type": "decision_input",
            "model": "llama/decider",
            "state": "The ticket is open.",
            "questions": {
                "q1": {
                    "type": "choice",
                    "instructions": "Kind?",
                    "options": [{"name": "bug"}, {"name": "ask", "description": "A question"}],
                },
                # JSONB orders object keys by length first; list positions must survive instead.
                "q3": {"type": "choice", "instructions": "Order?", "options": [{"name": "zebra"}, {"name": "ox"}]},
                "q2": {"type": "noul", "instructions": "Urgent?"},
            },
        }
    )
    result_part = parse_content_part(
        {
            "type": "decision_output",
            "model": "llama/decider",
            "answers": {
                "q1": {"type": "choice", "choice": "bug", "probabilities": {"bug": 0.75, "ask": 0.25}},
                "q2": {"type": "noul", "noul": 0.5},
            },
            "usage": {"input_tokens": 9, "output_tokens": 0},
        }
    )
    request_id, result_id = uuid.uuid4(), uuid.uuid4()
    await message_repo.add_session_message(
        session_id,
        DomainChatMessage(
            id=request_id,
            role=DomainMessageRole.USER,
            parts=[request_part],
            session_id=session_id,
            user_id=user_id,
            created_at=now,
        ),
    )
    await message_repo.add_session_message(
        session_id,
        DomainChatMessage(
            id=result_id,
            role=DomainMessageRole.ASSISTANT,
            parts=[result_part],
            session_id=session_id,
            user_id=user_id,
            parent_chat_message_id=request_id,
            created_at=now,
        ),
    )

    restored_request = await message_repo.get_message_by_id(request_id)
    restored_result = await message_repo.get_message_by_id(result_id)

    assert restored_request is not None and restored_result is not None
    assert [p.model_dump(mode="json", exclude={"id"}) for p in restored_request.parts] == [
        request_part.model_dump(mode="json", exclude={"id"})
    ]
    assert [p.model_dump(mode="json", exclude={"id"}) for p in restored_result.parts] == [
        result_part.model_dump(mode="json", exclude={"id"})
    ]
    assert restored_request.text_content == ("The ticket is open. Kind? bug ask A question Urgent? Order? zebra ox")
    assert restored_result.text_content == "bug"
