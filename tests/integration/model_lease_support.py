"""Shared helpers for model lease integration tests."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from filomesa.infrastructure.database.models import User, UserRole


async def create_committed_user(database_url: str) -> uuid.UUID:
    engine = create_async_engine(database_url, echo=False)
    user_id = uuid.uuid4()
    try:
        async with AsyncSession(bind=engine, expire_on_commit=False) as session:
            session.add(
                User(
                    id=user_id,
                    username=f"lease_user_{user_id.hex[:12]}",
                    email=f"lease_{user_id.hex[:12]}@example.com",
                    role=UserRole.USER,
                    is_active=True,
                )
            )
            await session.commit()
    finally:
        await engine.dispose()
    return user_id
