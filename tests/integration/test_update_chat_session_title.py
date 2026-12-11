"""Integration test for UpdateChatSessionTitleUseCase.

Verifies that title updates are actually committed to the database.
"""

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.infrastructure.database.models import User
from filomesa.usecase.chat.update_chat_session_title import (
    UpdateChatSessionTitleUseCase,
    UpdateChatSessionTitleUseCaseRequest,
)
from tests.integration.runtime_write_test_utils import create_runtime_write_uow


@pytest.mark.asyncio
async def test_update_title_persists_to_database(db_session: AsyncSession, db_user: User) -> None:
    """Test that title updates are actually committed to the database.

    This test verifies that the UpdateChatSessionTitleUseCase correctly
    commits changes to the database using the Unit of Work pattern.
    Without proper commit(), the title update would not persist.
    """
    # Setup: Create initial session
    user_id = db_user.id
    assert user_id is not None
    session_id = uuid.uuid4()

    def session_factory() -> AsyncSession:
        return db_session

    uow = create_runtime_write_uow(session_factory)

    # Create initial session with original title
    async with uow:
        initial_session = ChatSession(
            id=session_id,
            user_id=user_id,
            title="Original Title",
            created_at=datetime.now(UTC),
            last_activity=datetime.now(UTC),
        )
        await uow.chat_session_command.create_session(initial_session)
        await uow.commit()

    # Execute: Update the title
    usecase = UpdateChatSessionTitleUseCase(uow)
    request = UpdateChatSessionTitleUseCaseRequest(
        session_id=session_id,
        user_id=user_id,
        title="Updated Title",
        expected_revision=1,
    )

    result = await usecase.execute(request)

    # Verify: The update was committed and persists in database
    # This verification would FAIL if commit() was not called
    async with uow:
        retrieved = await uow.chat_session_query.get_session_by_id(session_id)
        assert retrieved is not None
        assert retrieved.title == "Updated Title"  # Would fail without commit()
        assert result.session.title == "Updated Title"


@pytest.mark.asyncio
async def test_update_title_with_nonexistent_session_raises_error(
    db_session: AsyncSession,
):
    """Test that updating a non-existent session raises appropriate error."""
    user_id = uuid.uuid4()
    nonexistent_session_id = uuid.uuid4()

    def session_factory() -> AsyncSession:
        return db_session

    uow = create_runtime_write_uow(session_factory)
    usecase = UpdateChatSessionTitleUseCase(uow)

    request = UpdateChatSessionTitleUseCaseRequest(
        session_id=nonexistent_session_id,
        user_id=user_id,
        expected_revision=1,
        title="New Title",
    )

    # Should raise AppException for non-existent session
    with pytest.raises(AppException):
        await usecase.execute(request)
