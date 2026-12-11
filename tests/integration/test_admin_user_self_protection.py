"""Integration coverage for actor-aware admin user self-protection."""

from __future__ import annotations

import uuid
from collections.abc import Callable
from unittest.mock import AsyncMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.infrastructure.database.models import User as UserModel
from filomesa.infrastructure.database.models import UserRole
from filomesa.infrastructure.database.repositories.user import UserRepository
from filomesa.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
from filomesa.usecase.user.delete import DeleteUserUseCase, DeleteUserUseCaseRequest
from filomesa.usecase.user.update import UpdateUserUseCase, UpdateUserUseCaseRequest
from tests.unit.stubs.domain_services import create_stub_password_domain_service


def _build_self_demotion_request(user_id: uuid.UUID) -> UpdateUserUseCaseRequest:
    return UpdateUserUseCaseRequest(user_id=user_id, actor_user_id=user_id, role=UserRole.USER)


def _build_self_deactivation_request(user_id: uuid.UUID) -> UpdateUserUseCaseRequest:
    return UpdateUserUseCaseRequest(user_id=user_id, actor_user_id=user_id, is_active=False)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "request_factory",
    [
        pytest.param(_build_self_demotion_request, id="self-demotion"),
        pytest.param(_build_self_deactivation_request, id="self-deactivation"),
    ],
)
async def test_admin_self_update_is_rejected_without_persistence_mutation(
    integration_database_url: str,
    request_factory: Callable[[uuid.UUID], UpdateUserUseCaseRequest],
) -> None:
    """Self-demotion and self-deactivation are rejected before the DB mutation."""
    engine = create_async_engine(integration_database_url)
    user_id = uuid.uuid4()

    try:
        async with AsyncSession(engine, expire_on_commit=False) as seed_session:
            seed_session.add(
                UserModel(
                    id=user_id,
                    username=f"self-protection-{user_id.hex[:12]}",
                    email=f"self-protection-{user_id.hex[:12]}@example.com",
                    role=UserRole.ADMIN,
                    is_active=True,
                )
            )
            await seed_session.commit()

        def session_factory() -> AsyncSession:
            return AsyncSession(engine, expire_on_commit=False)

        use_case = UpdateUserUseCase(SqlAlchemyUnitOfWork(session_factory), create_stub_password_domain_service())

        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request_factory(user_id))

        assert exc_info.value.error_code is AuthErrorCode.ADMIN_SELF_OPERATION_FORBIDDEN

        async with AsyncSession(engine) as read_session:
            persisted_user = await UserRepository(read_session).get_user_by_id(user_id)

        assert persisted_user is not None
        assert persisted_user.role is UserRole.ADMIN
        assert persisted_user.is_active is True
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_admin_self_delete_is_rejected_without_persistence_mutation(integration_database_url: str) -> None:
    """Self-delete is rejected and the target row remains persisted."""
    engine = create_async_engine(integration_database_url)
    user_id = uuid.uuid4()

    try:
        async with AsyncSession(engine, expire_on_commit=False) as seed_session:
            seed_session.add(
                UserModel(
                    id=user_id,
                    username=f"self-delete-{user_id.hex[:12]}",
                    email=f"self-delete-{user_id.hex[:12]}@example.com",
                    role=UserRole.ADMIN,
                    is_active=True,
                )
            )
            await seed_session.commit()

        def session_factory() -> AsyncSession:
            return AsyncSession(engine, expire_on_commit=False)

        use_case = DeleteUserUseCase(
            SqlAlchemyUnitOfWork(session_factory),
            create_stub_password_domain_service(),
            AsyncMock(spec=MediaStorageInterface),
        )

        with pytest.raises(AppException) as exc_info:
            await use_case.execute(DeleteUserUseCaseRequest(user_id=user_id, actor_user_id=user_id))

        assert exc_info.value.error_code is AuthErrorCode.ADMIN_SELF_OPERATION_FORBIDDEN

        async with AsyncSession(engine) as read_session:
            persisted_user = await UserRepository(read_session).get_user_by_id(user_id)

        assert persisted_user is not None
        assert persisted_user.role is UserRole.ADMIN
        assert persisted_user.is_active is True
    finally:
        await engine.dispose()
