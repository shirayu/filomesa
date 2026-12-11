"""Integration tests for admin user updates."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from filomesa.infrastructure.database.models import User as UserModel
from filomesa.infrastructure.database.models import UserRole
from filomesa.infrastructure.database.repositories.user import UserRepository
from filomesa.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
from filomesa.usecase.user.update import UpdateUserUseCase, UpdateUserUseCaseRequest
from tests.unit.stubs.domain_services import create_stub_password_domain_service


@pytest.mark.asyncio
async def test_admin_user_update_is_visible_from_a_new_database_session(integration_database_url: str) -> None:
    """A successful update must remain visible after the request session closes."""
    engine = create_async_engine(integration_database_url)
    user_id = uuid.uuid4()
    original_username = f"admin_original_{user_id.hex[:12]}"
    updated_username = f"admin_updated_{user_id.hex[:12]}"

    try:
        async with AsyncSession(engine, expire_on_commit=False) as seed_session:
            seed_session.add(
                UserModel(
                    id=user_id,
                    username=original_username,
                    email=f"{original_username}@example.com",
                    role=UserRole.ADMIN,
                    is_active=True,
                )
            )
            await seed_session.commit()

        def session_factory() -> AsyncSession:
            return AsyncSession(engine, expire_on_commit=False)

        use_case = UpdateUserUseCase(
            SqlAlchemyUnitOfWork(session_factory),
            create_stub_password_domain_service(),
        )
        response = await use_case.execute(
            UpdateUserUseCaseRequest(user_id=user_id, actor_user_id=uuid.uuid4(), username=updated_username)
        )

        assert response.user.username == updated_username

        async with AsyncSession(engine) as read_session:
            persisted_user = await UserRepository(read_session).get_user_by_id(user_id)

        assert persisted_user is not None
        assert persisted_user.username == updated_username
    finally:
        await engine.dispose()
