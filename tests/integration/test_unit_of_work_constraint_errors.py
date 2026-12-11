"""Integration coverage for PostgreSQL constraint classification at the UoW boundary."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from filomesa.domain.errors.codes import DatabaseErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.infrastructure.database.unit_of_work import RuntimeWriteUnitOfWork
from tests.integration.conftest import build_test_message, build_test_session
from tests.integration.runtime_write_test_utils import create_runtime_write_uow


@pytest_asyncio.fixture
async def pg_uow(integration_database_url: str) -> AsyncIterator[RuntimeWriteUnitOfWork]:
    """Provide a runtime-capability UoW backed by PostgreSQL."""
    engine = create_async_engine(integration_database_url)

    def session_factory() -> AsyncSession:
        return AsyncSession(engine)

    try:
        yield create_runtime_write_uow(session_factory)
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_foreign_key_commit_failure_is_safe_and_rolls_back_staged_rows(
    pg_uow: RuntimeWriteUnitOfWork,
) -> None:
    """A real PostgreSQL FK failure becomes a 409-mappable error without partial persistence."""
    session_id = uuid.uuid4()
    missing_parent_id = uuid.uuid4()
    now = datetime.now(UTC)

    with pytest.raises(AppException) as exc_info:
        async with pg_uow:
            user = await pg_uow.user.create_user(
                username=f"constraint_{uuid.uuid4().hex[:12]}",
                email=None,
            )
            assert user.id is not None
            await pg_uow.chat_session_command.create_session(
                build_test_session(
                    session_id,
                    user.id,
                    title="constraint test",
                    created_at=now,
                    last_activity=now,
                )
            )
            message = build_test_message(
                uuid.uuid4(),
                session_id,
                user.id,
                role=MessageRole.ASSISTANT,
                content="orphaned parent",
                created_at=now,
            )
            message.parent_chat_message_id = missing_parent_id
            await pg_uow.chat_message_command.add_session_message(session_id, message)
            await pg_uow.commit()

    assert exc_info.value.error_code == DatabaseErrorCode.CONSTRAINT_VIOLATION

    async with pg_uow:
        assert await pg_uow.chat_session_query.get_session_by_id(session_id) is None
