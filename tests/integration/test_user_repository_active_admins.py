"""Integration coverage for the active-administrator repository query."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from filomesa.domain.value_objects.user_role import UserRole
from filomesa.infrastructure.database.models import User as UserModel
from filomesa.infrastructure.database.repositories.user import UserRepository


@pytest.mark.asyncio
async def test_active_admins_excludes_inactive_and_regular_users_and_returns_id_order(
    isolated_database_url: str,
) -> None:
    """Return only active admins, sorted by ID rather than insertion order."""
    low_admin_id = uuid.UUID("00000000-0000-0000-0000-000000000010")
    high_admin_id = uuid.UUID("00000000-0000-0000-0000-000000000040")
    inactive_admin_id = uuid.UUID("00000000-0000-0000-0000-000000000020")
    regular_user_id = uuid.UUID("00000000-0000-0000-0000-000000000030")
    engine = create_async_engine(isolated_database_url)
    try:
        async with AsyncSession(engine, expire_on_commit=False) as session:
            baseline_admin = await session.scalar(select(UserModel).limit(1))
            assert baseline_admin is not None
            baseline_admin.is_active = False

            session.add_all(
                [
                    UserModel(
                        id=high_admin_id,
                        username="query-high-admin",
                        email="query-high-admin@example.com",
                        role=UserRole.ADMIN,
                        is_active=True,
                    ),
                    UserModel(
                        id=inactive_admin_id,
                        username="query-inactive-admin",
                        email="query-inactive-admin@example.com",
                        role=UserRole.ADMIN,
                        is_active=False,
                    ),
                    UserModel(
                        id=regular_user_id,
                        username="query-regular-user",
                        email="query-regular-user@example.com",
                        role=UserRole.USER,
                        is_active=True,
                    ),
                    UserModel(
                        id=low_admin_id,
                        username="query-low-admin",
                        email="query-low-admin@example.com",
                        role=UserRole.ADMIN,
                        is_active=True,
                    ),
                ]
            )
            await session.commit()

            result = await UserRepository(session).get_active_admins_for_update()

        assert [user.id for user in result] == [low_admin_id, high_admin_id]
    finally:
        await engine.dispose()
