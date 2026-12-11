"""Integration coverage for the last-active-admin invariant."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Callable
from unittest.mock import AsyncMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.infrastructure.database.models import User as UserModel
from filomesa.infrastructure.database.models import UserRole
from filomesa.infrastructure.database.repositories.user import UserRepository
from filomesa.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
from filomesa.usecase.user.delete import DeleteUserUseCase, DeleteUserUseCaseRequest
from filomesa.usecase.user.update import UpdateUserUseCase, UpdateUserUseCaseRequest, UpdateUserUseCaseResponse
from tests.unit.stubs.domain_services import create_stub_password_domain_service


async def _active_admins(database_url: str) -> list[User]:
    engine = create_async_engine(database_url)
    try:
        async with AsyncSession(engine, expire_on_commit=False) as session:
            return await UserRepository(session).get_active_admins_for_update()
    finally:
        await engine.dispose()


async def _seed_user(database_url: str, *, role: UserRole, is_active: bool = True) -> uuid.UUID:
    user_id = uuid.uuid4()
    engine = create_async_engine(database_url)
    try:
        async with AsyncSession(engine, expire_on_commit=False) as session:
            session.add(
                UserModel(
                    id=user_id,
                    username=f"last-admin-{user_id.hex[:12]}",
                    email=f"last-admin-{user_id.hex[:12]}@example.com",
                    role=role,
                    is_active=is_active,
                )
            )
            await session.commit()
    finally:
        await engine.dispose()
    return user_id


def _session_factory(database_url: str) -> Callable[[], AsyncSession]:
    engine = create_async_engine(database_url)

    def factory() -> AsyncSession:
        return AsyncSession(engine, expire_on_commit=False)

    return factory


@pytest.mark.asyncio
@pytest.mark.parametrize("mutation", ["demote", "deactivate"])
async def test_only_active_admin_cannot_be_demoted_or_deactivated(
    isolated_database_url: str,
    mutation: str,
) -> None:
    """The only active administrator is protected by a dedicated conflict error."""
    admin = (await _active_admins(isolated_database_url))[0]
    assert admin.id is not None
    use_case = UpdateUserUseCase(
        SqlAlchemyUnitOfWork(_session_factory(isolated_database_url)),
        create_stub_password_domain_service(),
    )
    request = UpdateUserUseCaseRequest(
        user_id=admin.id,
        actor_user_id=uuid.uuid4(),
        role=UserRole.USER if mutation == "demote" else None,
        is_active=False if mutation == "deactivate" else None,
    )

    with pytest.raises(AppException) as exc_info:
        await use_case.execute(request)

    assert exc_info.value.error_code is ValidationErrorCode.LAST_ACTIVE_ADMIN_PROTECTED
    persisted = (await _active_admins(isolated_database_url))[0]
    assert persisted.id == admin.id
    assert persisted.role is UserRole.ADMIN
    assert persisted.is_active is True


@pytest.mark.asyncio
async def test_only_active_admin_cannot_be_deleted(isolated_database_url: str) -> None:
    """Deleting the only active administrator is rejected before persistence mutation."""
    admin = (await _active_admins(isolated_database_url))[0]
    assert admin.id is not None
    use_case = DeleteUserUseCase(
        SqlAlchemyUnitOfWork(_session_factory(isolated_database_url)),
        create_stub_password_domain_service(),
        AsyncMock(spec=MediaStorageInterface),
    )

    with pytest.raises(AppException) as exc_info:
        await use_case.execute(DeleteUserUseCaseRequest(user_id=admin.id, actor_user_id=uuid.uuid4()))

    assert exc_info.value.error_code is ValidationErrorCode.LAST_ACTIVE_ADMIN_PROTECTED
    persisted = (await _active_admins(isolated_database_url))[0]
    assert persisted.id == admin.id


@pytest.mark.asyncio
async def test_non_admin_deactivation_is_unchanged(isolated_database_url: str) -> None:
    """A non-admin may still be deactivated successfully."""
    user_id = await _seed_user(isolated_database_url, role=UserRole.USER)
    use_case = UpdateUserUseCase(
        SqlAlchemyUnitOfWork(_session_factory(isolated_database_url)),
        create_stub_password_domain_service(),
    )

    result = await use_case.execute(
        UpdateUserUseCaseRequest(user_id=user_id, actor_user_id=uuid.uuid4(), is_active=False)
    )

    assert result.user.id == user_id
    assert result.user.is_active is False


@pytest.mark.asyncio
async def test_concurrent_admin_demotion_allows_at_most_one_success(
    isolated_database_url: str,
) -> None:
    """Two independent UoWs cannot both remove the final active administrator."""
    first_admin = (await _active_admins(isolated_database_url))[0]
    assert first_admin.id is not None
    second_admin_id = await _seed_user(isolated_database_url, role=UserRole.ADMIN)
    password_service = create_stub_password_domain_service()

    async def demote(user_id: uuid.UUID) -> UpdateUserUseCaseResponse | AppException:
        use_case = UpdateUserUseCase(SqlAlchemyUnitOfWork(_session_factory(isolated_database_url)), password_service)
        try:
            return await use_case.execute(
                UpdateUserUseCaseRequest(user_id=user_id, actor_user_id=uuid.uuid4(), role=UserRole.USER)
            )
        except AppException as exc:
            return exc

    first_result, second_result = await asyncio.gather(demote(first_admin.id), demote(second_admin_id))
    results = [first_result, second_result]
    successes = [result for result in results if not isinstance(result, AppException)]
    failures = [result for result in results if isinstance(result, AppException)]

    assert len(successes) == 1
    assert len(failures) == 1
    assert failures[0].error_code is ValidationErrorCode.LAST_ACTIVE_ADMIN_PROTECTED
    assert len(await _active_admins(isolated_database_url)) == 1
