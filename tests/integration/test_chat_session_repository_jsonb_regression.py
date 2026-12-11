"""Regression tests for JSONB path constants used by ChatSessionRepositoryImpl.

Split out from test_chat_session_repository.py to keep each file focused on one
responsibility and within the backend test line-count limit.
"""

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.value_objects.generation_record import GenerationRequestSnapshot
from filomesa.domain.value_objects.message_role import MessageRole as DomainMessageRole
from filomesa.infrastructure.database.repositories._json_keys import (
    GENERATION_REQUEST_MODEL_KEY,
)
from filomesa.infrastructure.database.repositories.chat_message import ChatMessageRepositoryImpl
from filomesa.infrastructure.database.repositories.chat_session import ChatSessionRepositoryImpl
from tests.integration.conftest import build_test_message, build_test_session, create_test_user


@pytest.mark.asyncio
async def test_generation_request_model_jsonb_path_regression(db_session: AsyncSession) -> None:
    """Regression: generation_request["model"] JSONB path must resolve via GENERATION_REQUEST_MODEL_KEY.

    If GenerationRequestSnapshot.model is renamed, _json_keys.py must be updated too.
    This test catches the silent runtime breakage where list_user_sessions()
    would return models_used=None without any error.
    """
    session_repo = ChatSessionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)
    user_id = await create_test_user(db_session)
    now = datetime.now(UTC)
    session_id = uuid.uuid4()

    await session_repo.create_session(
        build_test_session(session_id, user_id, title="Regression", created_at=now, last_activity=now)
    )

    assert GENERATION_REQUEST_MODEL_KEY in GenerationRequestSnapshot.model_fields

    model_value = "regression-model"
    await message_repo.add_session_message(
        session_id,
        build_test_message(
            uuid.uuid4(),
            session_id,
            user_id,
            role=DomainMessageRole.ASSISTANT,
            content="response",
            created_at=now,
            model=model_value,
        ),
    )

    sessions = await session_repo.list_user_sessions(user_id, offset=0, limit=5)

    assert len(sessions) == 1
    assert sessions[0].metadata is not None
    assert sessions[0].metadata.models_used == [model_value], (
        f"JSONB path generation_request['{GENERATION_REQUEST_MODEL_KEY}'] did not resolve. "
        "Check that _json_keys.GENERATION_REQUEST_MODEL_KEY matches GenerationRequestSnapshot field name."
    )
