"""Tests for user expiration update semantics."""

import uuid
from datetime import UTC, datetime

import pytest

from filomesa.domain.entities.user import User
from filomesa.infrastructure.database.models import UserRole
from filomesa.usecase.user.update import UpdateUserUseCase, UpdateUserUseCaseRequest
from tests.unit.stubs.domain_services import create_stub_password_domain_service
from tests.unit.stubs.unit_of_work import StubUnitOfWork


@pytest.fixture
def user_context() -> tuple[UpdateUserUseCase, StubUnitOfWork, uuid.UUID, uuid.UUID, User]:
    uow = StubUnitOfWork()
    user_id = uuid.UUID("00000000-0000-0000-0000-000000000101")
    actor_user_id = uuid.UUID("00000000-0000-0000-0000-000000000102")
    user = User(
        id=user_id,
        username="expiration-user",
        role=UserRole.USER,
        expires_at=datetime(2030, 1, 1, tzinfo=UTC),
    )
    uow.user._users[user_id] = user
    return UpdateUserUseCase(uow, create_stub_password_domain_service()), uow, user_id, actor_user_id, user


@pytest.mark.asyncio
async def test_omitted_expiration_preserves_existing_value(
    user_context: tuple[UpdateUserUseCase, StubUnitOfWork, uuid.UUID, uuid.UUID, User],
) -> None:
    use_case, _uow, user_id, actor_user_id, user = user_context
    expiration = user.expires_at

    result = await use_case.execute(
        UpdateUserUseCaseRequest(user_id=user_id, actor_user_id=actor_user_id, username="renamed-user")
    )

    assert result.user.expires_at == expiration


@pytest.mark.asyncio
async def test_explicit_null_clears_existing_expiration(
    user_context: tuple[UpdateUserUseCase, StubUnitOfWork, uuid.UUID, uuid.UUID, User],
) -> None:
    use_case, _uow, user_id, actor_user_id, _user = user_context

    result = await use_case.execute(
        UpdateUserUseCaseRequest(
            user_id=user_id,
            actor_user_id=actor_user_id,
            expires_at=None,
            expires_at_provided=True,
        )
    )

    assert result.user.expires_at is None
