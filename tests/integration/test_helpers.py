"""Shared integration test data setup."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.value_objects.identifiers import UserId
from filomesa.infrastructure.database.models import User, UserRole
from filomesa.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork


async def create_flushed_test_user(db_session: AsyncSession) -> UserId:
    """Insert an uncommitted user row into the caller-owned database session."""
    user = User(
        id=uuid.uuid4(),
        username=f"user_{uuid.uuid4().hex[:8]}",
        email=f"user_{uuid.uuid4().hex[:8]}@example.com",
        role=UserRole.USER,
        is_active=True,
    )
    db_session.add(user)
    await db_session.flush()
    assert user.id is not None
    return user.id


async def create_committed_test_user(uow: SqlAlchemyUnitOfWork) -> uuid.UUID:
    """Create a test user through the UoW and commit it."""
    async with uow:
        user = await uow.user.create_user(
            username=f"user_{uuid.uuid4().hex[:8]}",
            email=f"user_{uuid.uuid4().hex[:8]}@example.com",
            role=UserRole.USER,
        )
        await uow.commit()
    assert user.id is not None
    return user.id
