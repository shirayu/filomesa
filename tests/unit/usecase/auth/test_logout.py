"""Tests for LogoutUseCase."""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest

from filomesa.domain.entities.auth_session import AuthSession
from filomesa.domain.entities.refresh_session import RefreshSession
from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.auth_session_token import AuthSessionTokenHash
from filomesa.domain.value_objects.identifiers import (
    generate_auth_session_id,
    generate_refresh_session_id,
    generate_refresh_token_family_id,
)
from filomesa.domain.value_objects.refresh_token import RefreshTokenHash
from filomesa.usecase.auth.logout import LogoutUseCase, LogoutUseCaseRequest, LogoutUseCaseResponse
from tests.unit.stubs.unit_of_work import StubUnitOfWork


class TestLogoutUseCase:
    """Test cases for LogoutUseCase."""

    @pytest.fixture
    def stub_uow(self) -> StubUnitOfWork:
        return StubUnitOfWork()

    @pytest.fixture
    def use_case(self, stub_uow: StubUnitOfWork) -> LogoutUseCase:
        return LogoutUseCase(stub_uow)

    @pytest.fixture
    def sample_user(self, stub_uow: StubUnitOfWork, sample_user_factory: Callable[..., User]) -> User:
        user = sample_user_factory()
        assert user.id is not None
        stub_uow._user._users[user.id] = user
        return user

    @pytest.mark.asyncio
    async def test_logout_revokes_current_session_only(
        self, use_case: LogoutUseCase, stub_uow: StubUnitOfWork, sample_user: User
    ) -> None:
        """Logout should revoke active auth and refresh sessions for the user."""
        user_id = sample_user.id
        assert user_id is not None
        current_auth_session = AuthSession(
            id=generate_auth_session_id(),
            user_id=user_id,
            token_hash=AuthSessionTokenHash.validate("a" * 64),
            expires_at=datetime.now(UTC) + timedelta(hours=1),
            refresh_session_id=generate_refresh_session_id(),
        )
        current_refresh_session = RefreshSession(
            id=current_auth_session.refresh_session_id,
            user_id=user_id,
            token_hash=RefreshTokenHash.validate("b" * 64),
            token_family_id=generate_refresh_token_family_id(),
            expires_at=datetime.now(UTC) + timedelta(days=30),
        )
        other_auth_session = AuthSession(
            id=generate_auth_session_id(),
            user_id=user_id,
            token_hash=AuthSessionTokenHash.validate("c" * 64),
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        )
        await stub_uow.auth_session.add(current_auth_session)
        await stub_uow.auth_session.add(other_auth_session)
        await stub_uow.refresh_session.add(current_refresh_session)
        assert current_auth_session.id is not None
        assert current_auth_session.refresh_session_id is not None

        result = await use_case.execute(
            LogoutUseCaseRequest(
                user_id=user_id,
                auth_session_id=current_auth_session.id,
                refresh_session_id=current_auth_session.refresh_session_id,
            )
        )

        assert isinstance(result, LogoutUseCaseResponse)
        assert stub_uow._user.get_user_by_id_for_update_calls.call_count == 1
        assert result.remaining_active_session_count == 1
        assert current_auth_session.is_revoked()
        assert current_refresh_session.is_revoked()
        assert not other_auth_session.is_revoked()
        stub_uow.assert_committed()

    @pytest.mark.asyncio
    async def test_logout_does_not_mutate_token_version(self, stub_uow: StubUnitOfWork, sample_user: User) -> None:
        """Session invalidation no longer depends on token_version."""
        user_id = sample_user.id
        assert user_id is not None

        use_case = LogoutUseCase(stub_uow)
        session = AuthSession(
            id=generate_auth_session_id(),
            user_id=user_id,
            token_hash=AuthSessionTokenHash.validate("d" * 64),
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        )
        await stub_uow.auth_session.add(session)
        assert session.id is not None
        await use_case.execute(LogoutUseCaseRequest(user_id=user_id, auth_session_id=session.id))

        stored_user = stub_uow._user._users[user_id]
        assert stored_user.token_version == 0

    @pytest.mark.asyncio
    async def test_logout_user_not_found_raises(self, use_case: LogoutUseCase) -> None:
        """Logout with unknown user_id should raise USER_NOT_FOUND."""
        unknown_id = uuid.UUID("00000000-0000-0000-0000-000000000099")

        with pytest.raises(AppException) as exc_info:
            await use_case.execute(
                LogoutUseCaseRequest(
                    user_id=unknown_id,
                    auth_session_id=generate_auth_session_id(),
                )
            )

        assert exc_info.value.error_code == AuthErrorCode.USER_NOT_FOUND

    @pytest.mark.asyncio
    @pytest.mark.parametrize("session_kind", ["missing", "owned-by-another-user"])
    async def test_logout_rejects_invalid_auth_session(
        self,
        use_case: LogoutUseCase,
        stub_uow: StubUnitOfWork,
        sample_user: User,
        session_kind: str,
    ) -> None:
        user_id = sample_user.id
        assert user_id is not None
        session_id = generate_auth_session_id()
        if session_kind == "owned-by-another-user":
            other_user = User(id=uuid.uuid4(), username="other", email="other@example.com")
            assert other_user.id is not None
            stub_uow._user._users[other_user.id] = other_user
            await stub_uow.auth_session.add(
                AuthSession(
                    id=session_id,
                    user_id=other_user.id,
                    token_hash=AuthSessionTokenHash.validate("a" * 64),
                    expires_at=datetime.now(UTC) + timedelta(hours=1),
                )
            )

        with pytest.raises(AppException) as exc_info:
            await use_case.execute(LogoutUseCaseRequest(user_id=user_id, auth_session_id=session_id))

        assert exc_info.value.error_code == AuthErrorCode.TOKEN_INVALID
        stub_uow.assert_not_committed()

    @pytest.mark.asyncio
    async def test_logout_rejects_mismatched_refresh_session(
        self, use_case: LogoutUseCase, stub_uow: StubUnitOfWork, sample_user: User
    ) -> None:
        user_id = sample_user.id
        assert user_id is not None
        session = AuthSession(
            id=generate_auth_session_id(),
            user_id=user_id,
            token_hash=AuthSessionTokenHash.validate("a" * 64),
            expires_at=datetime.now(UTC) + timedelta(hours=1),
            refresh_session_id=generate_refresh_session_id(),
        )
        await stub_uow.auth_session.add(session)
        assert session.id is not None

        with pytest.raises(AppException) as exc_info:
            await use_case.execute(
                LogoutUseCaseRequest(
                    user_id=user_id,
                    auth_session_id=session.id,
                    refresh_session_id=generate_refresh_session_id(),
                )
            )

        assert exc_info.value.error_code == AuthErrorCode.TOKEN_INVALID
        stub_uow.assert_not_committed()
