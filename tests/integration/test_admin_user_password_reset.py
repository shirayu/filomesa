"""Integration tests for administrator password reset safety."""

from __future__ import annotations

import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from filomesa.domain.entities.auth_session import AuthSession
from filomesa.domain.entities.refresh_session import RefreshSession
from filomesa.domain.repositories.refresh_session_repository import RefreshSessionUserRevokerRepositoryInterface
from filomesa.domain.services.password_service import PasswordDomainService
from filomesa.domain.value_objects.auth_session_token import AuthSessionTokenHash
from filomesa.domain.value_objects.refresh_token import RefreshTokenHash
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.infrastructure.database.unit_of_work import OperatorUnitOfWork, SqlAlchemyUnitOfWork
from filomesa.infrastructure.security.password_hasher import BoundedPasswordHasher
from filomesa.infrastructure.security.services import PasswordSecurityService
from filomesa.usecase.auth.reset_password import ResetPasswordUseCase, ResetPasswordUseCaseRequest
from filomesa.usecase.user.update import UpdateUserUseCase, UpdateUserUseCaseRequest
from tests.integration.conftest import DatabaseIdentityTestCredentials


class _FailingRefreshSessionUserRevoker(RefreshSessionUserRevokerRepositoryInterface):
    async def revoke_all_for_user(self, user_id: uuid.UUID, revoked_at: datetime) -> int:
        del user_id, revoked_at
        raise RuntimeError("refresh session revocation failed")


class _FailingRefreshSessionRevocationUnitOfWork(SqlAlchemyUnitOfWork):
    def __init__(self, session_factory: Callable[[], AsyncSession]) -> None:
        super().__init__(session_factory)
        self._failing_revoker = _FailingRefreshSessionUserRevoker()

    @property
    def refresh_session_user_revoker(self) -> RefreshSessionUserRevokerRepositoryInterface:
        return self._failing_revoker


@pytest.fixture
def production_password_service() -> Iterator[PasswordDomainService]:
    password_hasher = BoundedPasswordHasher(PasswordSecurityService())
    try:
        yield PasswordDomainService(PasswordSecurityService(), password_hasher)
    finally:
        password_hasher.close()


async def _seed_user_with_sessions(
    database_url: str,
    password_service: PasswordDomainService,
    *,
    username: str,
    role: UserRole = UserRole.USER,
) -> tuple[uuid.UUID, str, AuthSessionTokenHash, RefreshTokenHash]:
    engine = create_async_engine(database_url)
    old_password = "OldPassword123!"
    password_hash = await password_service.create_secure_password_hash(old_password)
    auth_token_hash = AuthSessionTokenHash.validate(uuid.uuid4().hex * 2)
    refresh_token_hash = RefreshTokenHash.validate(uuid.uuid4().hex * 2)
    now = datetime.now(UTC)

    def session_factory() -> AsyncSession:
        return AsyncSession(engine, expire_on_commit=False)

    try:
        async with SqlAlchemyUnitOfWork(session_factory) as uow:
            user = await uow.user.create_user(
                username=username,
                email=f"{username}@example.com",
                role=role,
            )
            assert user.id is not None
            await uow.local_credential.create(user.id, password_hash, now)
            refresh_session = await uow.refresh_session.add(
                RefreshSession(
                    user_id=user.id,
                    token_hash=refresh_token_hash,
                    token_family_id=uuid.uuid4(),
                    expires_at=now + timedelta(days=30),
                )
            )
            await uow.auth_session.add(
                AuthSession(
                    user_id=user.id,
                    token_hash=auth_token_hash,
                    expires_at=now + timedelta(hours=1),
                    refresh_session_id=refresh_session.id,
                )
            )
            await uow.commit()
            return user.id, old_password, auth_token_hash, refresh_token_hash
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_admin_password_reset_persists_hash_and_revokes_sessions(
    integration_database_url: str,
    production_password_service: PasswordDomainService,
) -> None:
    """Reset should replace the password and revoke both session families atomically."""
    username = f"reset_{uuid.uuid4().hex[:12]}"
    user_id, old_password, auth_token_hash, refresh_token_hash = await _seed_user_with_sessions(
        integration_database_url,
        production_password_service,
        username=username,
        role=UserRole.ADMIN,
    )
    engine = create_async_engine(integration_database_url)

    def session_factory() -> AsyncSession:
        return AsyncSession(engine, expire_on_commit=False)

    try:
        use_case = UpdateUserUseCase(SqlAlchemyUnitOfWork(session_factory), production_password_service)
        new_password = "NewPassword456!"
        await use_case.execute(UpdateUserUseCaseRequest(user_id=user_id, actor_user_id=user_id, password=new_password))

        async with SqlAlchemyUnitOfWork(session_factory) as read_uow:
            persisted = await read_uow.local_credential.get_user_with_password_hash(username)
            assert persisted is not None
            _, password_hash = persisted
            assert await production_password_service.authenticate_password(old_password, password_hash) is False
            assert await production_password_service.authenticate_password(new_password, password_hash) is True

            auth_session = await read_uow.auth_session.get_by_token_hash(auth_token_hash)
            refresh_session = await read_uow.refresh_session.get_by_token_hash(refresh_token_hash)
            assert auth_session is not None
            assert refresh_session is not None
            assert auth_session.revoked_at is not None
            assert refresh_session.revoked_at is not None
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_admin_password_reset_failure_rolls_back_user_and_sessions(
    integration_database_url: str,
    production_password_service: PasswordDomainService,
) -> None:
    """A session revocation failure must leave persisted credentials and sessions unchanged."""
    username = f"reset_failure_{uuid.uuid4().hex[:12]}"
    user_id, old_password, auth_token_hash, refresh_token_hash = await _seed_user_with_sessions(
        integration_database_url,
        production_password_service,
        username=username,
    )
    engine = create_async_engine(integration_database_url)

    def session_factory() -> AsyncSession:
        return AsyncSession(engine, expire_on_commit=False)

    try:
        use_case = UpdateUserUseCase(
            _FailingRefreshSessionRevocationUnitOfWork(session_factory),
            production_password_service,
        )
        with pytest.raises(RuntimeError, match="refresh session revocation failed"):
            await use_case.execute(
                UpdateUserUseCaseRequest(user_id=user_id, actor_user_id=uuid.uuid4(), password="NewPassword456!")
            )

        async with SqlAlchemyUnitOfWork(session_factory) as read_uow:
            persisted = await read_uow.local_credential.get_user_with_password_hash(username)
            assert persisted is not None
            _, password_hash = persisted
            assert await production_password_service.authenticate_password(old_password, password_hash) is True
            assert await production_password_service.authenticate_password("NewPassword456!", password_hash) is False

            auth_session = await read_uow.auth_session.get_by_token_hash(auth_token_hash)
            refresh_session = await read_uow.refresh_session.get_by_token_hash(refresh_token_hash)
            assert auth_session is not None
            assert refresh_session is not None
            assert auth_session.revoked_at is None
            assert refresh_session.revoked_at is None
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_operator_password_reset_reads_back_argon2id_hash_and_revoked_sessions(
    isolated_database_url: str,
    database_identity_test_credentials: DatabaseIdentityTestCredentials,
    production_password_service: PasswordDomainService,
) -> None:
    """The operator reset use case must persist Argon2id and invalidate both session families."""
    username = f"operator_reset_{uuid.uuid4().hex[:12]}"
    _user_id, old_password, auth_token_hash, refresh_token_hash = await _seed_user_with_sessions(
        isolated_database_url,
        production_password_service,
        username=username,
        role=UserRole.ADMIN,
    )
    operator_engine = create_async_engine(
        database_identity_test_credentials.operator_url(isolated_database_url), hide_parameters=True
    )
    owner_engine = create_async_engine(isolated_database_url, hide_parameters=True)

    def operator_session_factory() -> AsyncSession:
        return AsyncSession(operator_engine, expire_on_commit=False)

    try:
        await ResetPasswordUseCase(OperatorUnitOfWork(operator_session_factory), production_password_service).execute(
            ResetPasswordUseCaseRequest(username=username, new_password="NewPassword456!")
        )

        def owner_session_factory() -> AsyncSession:
            return AsyncSession(owner_engine, expire_on_commit=False)

        async with SqlAlchemyUnitOfWork(owner_session_factory) as read_uow:
            persisted = await read_uow.local_credential.get_user_with_password_hash(username)
            assert persisted is not None
            _, password_hash = persisted
            assert password_hash.startswith("$argon2id$")
            assert await production_password_service.authenticate_password(old_password, password_hash) is False
            assert await production_password_service.authenticate_password("NewPassword456!", password_hash) is True

            auth_session = await read_uow.auth_session.get_by_token_hash(auth_token_hash)
            refresh_session = await read_uow.refresh_session.get_by_token_hash(refresh_token_hash)
            assert auth_session is not None
            assert refresh_session is not None
            assert auth_session.revoked_at is not None
            assert refresh_session.revoked_at is not None
    finally:
        await operator_engine.dispose()
        await owner_engine.dispose()
