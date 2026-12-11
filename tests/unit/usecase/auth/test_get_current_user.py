"""Tests for GetCurrentUserUseCase."""

import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from types import MethodType

import pytest

from filomesa.domain.entities.api_key import ApiKey
from filomesa.domain.entities.auth_session import AuthSession
from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.api_key_domain_service import ApiKeyDomainService
from filomesa.domain.value_objects.api_key import PlainApiKey
from filomesa.domain.value_objects.auth_session_token import AuthSessionTokenHash
from filomesa.domain.value_objects.identifiers import (
    AuthSessionId,
    RefreshSessionId,
    generate_auth_session_id,
    generate_refresh_session_id,
)
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.usecase.auth.get_current_user import (
    AuthCredentialSource,
    AuthMethod,
    GetCurrentUserUseCase,
    GetCurrentUserUseCaseRequest,
    GetCurrentUserUseCaseResponse,
)
from tests.unit.stubs.api_key_repositories import StubApiKeyRepository
from tests.unit.stubs.domain_services import (
    create_stub_api_key_domain_service,
    create_stub_auth_session_token_domain_service,
)
from tests.unit.stubs.other_services import StubEncryptionService
from tests.unit.stubs.unit_of_work import StubUnitOfWork

_SESSION_TOKEN = "s" * 43
_SESSION_HASH = AuthSessionTokenHash.validate("f" * 64)


class TestGetCurrentUserUseCase:
    """Test cases for GetCurrentUserUseCase."""

    @pytest.fixture
    def stub_uow(self) -> StubUnitOfWork:
        return StubUnitOfWork()

    @pytest.fixture
    def stub_api_key_repository(self) -> StubApiKeyRepository:
        return StubApiKeyRepository()

    @pytest.fixture
    def stub_api_key_domain_service(
        self,
        stub_api_key_repository: StubApiKeyRepository,
        stub_uow: StubUnitOfWork,
    ) -> ApiKeyDomainService:
        return create_stub_api_key_domain_service(stub_api_key_repository, stub_uow.user)

    @pytest.fixture
    def use_case(
        self,
        stub_uow: StubUnitOfWork,
        stub_api_key_domain_service: ApiKeyDomainService,
    ) -> GetCurrentUserUseCase:
        return GetCurrentUserUseCase(
            user_by_id_query=stub_uow.user_by_id_query,
            api_key_domain_service=stub_api_key_domain_service,
            auth_session_token_domain_service=create_stub_auth_session_token_domain_service(),
            uow=stub_uow,
        )

    @pytest.fixture
    def sample_user(self, stub_uow: StubUnitOfWork, sample_user_factory: Callable[..., User]) -> User:
        user = sample_user_factory()
        assert user.id is not None
        stub_uow._user._users[user.id] = user
        return user

    async def _add_session(
        self,
        stub_uow: StubUnitOfWork,
        sample_user: User,
        *,
        expires_at: datetime | None = None,
        revoked_at: datetime | None = None,
        refresh_session_id: RefreshSessionId | None = None,
    ) -> AuthSession:
        user_id = sample_user.id
        assert user_id is not None
        session = AuthSession(
            id=generate_auth_session_id(),
            user_id=user_id,
            token_hash=_SESSION_HASH,
            expires_at=expires_at or (datetime.now(UTC) + timedelta(minutes=10)),
            revoked_at=revoked_at,
            refresh_session_id=refresh_session_id,
        )
        await stub_uow.auth_session.add(session)
        return session

    @pytest.mark.asyncio
    async def test_get_current_user_with_session_success(
        self,
        use_case: GetCurrentUserUseCase,
        stub_uow: StubUnitOfWork,
        sample_user: User,
    ) -> None:
        session = await self._add_session(stub_uow, sample_user)

        result = await use_case.execute(GetCurrentUserUseCaseRequest(token=_SESSION_TOKEN))

        assert isinstance(result, GetCurrentUserUseCaseResponse)
        assert result.user.id == sample_user.id
        assert result.auth_method == AuthMethod.SESSION
        assert result.session_expires_at == session.expires_at
        assert result.auth_session_id == session.id
        assert result.refresh_session_id is None
        assert session.last_seen_at is not None
        stub_uow.assert_committed()

    @pytest.mark.asyncio
    async def test_session_last_seen_touch_is_throttled_at_sixty_second_boundary(
        self,
        use_case: GetCurrentUserUseCase,
        stub_uow: StubUnitOfWork,
        sample_user: User,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        baseline = datetime.now(UTC)
        session = await self._add_session(stub_uow, sample_user)
        session.last_seen_at = baseline
        touch_calls: list[datetime] = []
        persist = stub_uow.auth_session.touch_last_seen

        async def track_touch(session_id: AuthSessionId, last_seen_at: datetime) -> bool:
            touch_calls.append(last_seen_at)
            return await persist(session_id, last_seen_at)

        monkeypatch.setattr(stub_uow.auth_session, "touch_last_seen", track_touch)

        stub_uow.freeze_database_clock(baseline + timedelta(seconds=59, milliseconds=999))
        await use_case.execute(GetCurrentUserUseCaseRequest(token=_SESSION_TOKEN))
        assert session.last_seen_at == baseline
        assert touch_calls == []

        stub_uow.freeze_database_clock(baseline + timedelta(seconds=60))
        await use_case.execute(GetCurrentUserUseCaseRequest(token=_SESSION_TOKEN))
        assert session.last_seen_at == baseline + timedelta(seconds=60)
        assert touch_calls == [baseline + timedelta(seconds=60)]

    @pytest.mark.asyncio
    async def test_get_current_user_exposes_linked_refresh_session_identity(
        self,
        use_case: GetCurrentUserUseCase,
        stub_uow: StubUnitOfWork,
        sample_user: User,
    ) -> None:
        refresh_session_id = generate_refresh_session_id()
        session = await self._add_session(stub_uow, sample_user, refresh_session_id=refresh_session_id)

        result = await use_case.execute(GetCurrentUserUseCaseRequest(token=_SESSION_TOKEN))

        assert result.auth_session_id == session.id
        assert result.refresh_session_id == refresh_session_id

    @pytest.mark.asyncio
    async def test_get_current_user_token_missing(self, use_case: GetCurrentUserUseCase) -> None:
        with pytest.raises(AppException) as exc:
            await use_case.execute(GetCurrentUserUseCaseRequest(token="   "))

        assert exc.value.error_code == AuthErrorCode.TOKEN_MISSING

    @pytest.mark.asyncio
    async def test_get_current_user_invalid_session_token(
        self,
        use_case: GetCurrentUserUseCase,
    ) -> None:
        with pytest.raises(AppException) as exc:
            await use_case.execute(GetCurrentUserUseCaseRequest(token="not-a-session-token"))

        assert exc.value.error_code == AuthErrorCode.TOKEN_INVALID

    @pytest.mark.asyncio
    async def test_get_current_user_rejects_expired_session(
        self,
        use_case: GetCurrentUserUseCase,
        stub_uow: StubUnitOfWork,
        sample_user: User,
    ) -> None:
        await self._add_session(stub_uow, sample_user, expires_at=datetime.now(UTC) - timedelta(seconds=1))

        with pytest.raises(AppException) as exc:
            await use_case.execute(GetCurrentUserUseCaseRequest(token=_SESSION_TOKEN))

        assert exc.value.error_code == AuthErrorCode.TOKEN_EXPIRED

    @pytest.mark.asyncio
    async def test_get_current_user_rejects_revoked_session(
        self,
        use_case: GetCurrentUserUseCase,
        stub_uow: StubUnitOfWork,
        sample_user: User,
    ) -> None:
        await self._add_session(stub_uow, sample_user, revoked_at=datetime.now(UTC))

        with pytest.raises(AppException) as exc:
            await use_case.execute(GetCurrentUserUseCaseRequest(token=_SESSION_TOKEN))

        assert exc.value.error_code == AuthErrorCode.TOKEN_INVALID

    @pytest.mark.asyncio
    async def test_get_current_user_missing_session_row_raises_token_invalid(
        self,
        use_case: GetCurrentUserUseCase,
    ) -> None:
        with pytest.raises(AppException) as exc:
            await use_case.execute(GetCurrentUserUseCaseRequest(token=_SESSION_TOKEN))

        assert exc.value.error_code == AuthErrorCode.TOKEN_INVALID

    @pytest.mark.asyncio
    async def test_get_current_user_missing_user_raises_token_invalid(
        self,
        use_case: GetCurrentUserUseCase,
        stub_uow: StubUnitOfWork,
        sample_user: User,
    ) -> None:
        session = await self._add_session(stub_uow, sample_user)
        assert sample_user.id is not None
        del stub_uow._user._users[sample_user.id]

        with pytest.raises(AppException) as exc:
            await use_case.execute(GetCurrentUserUseCaseRequest(token=_SESSION_TOKEN))

        assert exc.value.error_code == AuthErrorCode.TOKEN_INVALID
        assert session.last_seen_at is None

    @pytest.mark.asyncio
    async def test_get_current_user_session_without_id_skips_last_seen_touch(
        self,
        use_case: GetCurrentUserUseCase,
        stub_uow: StubUnitOfWork,
        sample_user: User,
    ) -> None:
        user_id = sample_user.id
        assert user_id is not None
        session = AuthSession(
            id=generate_auth_session_id(),
            user_id=user_id,
            token_hash=_SESSION_HASH,
            expires_at=datetime.now(UTC) + timedelta(minutes=10),
        )
        await stub_uow.auth_session.add(session)
        session.id = None

        result = await use_case.execute(GetCurrentUserUseCaseRequest(token=_SESSION_TOKEN))

        assert result.user.id == sample_user.id
        assert session.last_seen_at is None
        stub_uow.assert_committed()

    @pytest.mark.asyncio
    async def test_get_current_user_rejects_inactive_user(
        self,
        use_case: GetCurrentUserUseCase,
        stub_uow: StubUnitOfWork,
        sample_user: User,
    ) -> None:
        sample_user.is_active = False
        await self._add_session(stub_uow, sample_user)

        with pytest.raises(AppException) as exc:
            await use_case.execute(GetCurrentUserUseCaseRequest(token=_SESSION_TOKEN))

        assert exc.value.error_code == AuthErrorCode.USER_INACTIVE

    @pytest.mark.asyncio
    async def test_get_current_user_rejects_expired_owner(
        self,
        use_case: GetCurrentUserUseCase,
        stub_uow: StubUnitOfWork,
        sample_user: User,
    ) -> None:
        database_now = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
        stub_uow._database_clock.now = database_now
        sample_user.expires_at = database_now
        await self._add_session(stub_uow, sample_user, expires_at=database_now + timedelta(minutes=1))

        with pytest.raises(AppException) as exc:
            await use_case.execute(GetCurrentUserUseCaseRequest(token=_SESSION_TOKEN))

        assert exc.value.error_code == AuthErrorCode.USER_INACTIVE

    @pytest.mark.asyncio
    @pytest.mark.parametrize("api_key_scope", [UserRole.ADMIN, UserRole.USER])
    async def test_get_current_user_api_key_success(
        self,
        use_case: GetCurrentUserUseCase,
        stub_api_key_repository: StubApiKeyRepository,
        sample_user: User,
        api_key_scope: UserRole,
    ) -> None:
        api_key_plain = PlainApiKey.validate("valid_api_key_123")
        api_key_hashed = StubEncryptionService().hash_api_key(api_key_plain)

        user_id = sample_user.id
        assert user_id is not None
        stub_api_key_repository.add_api_key(
            ApiKey(
                id=uuid.uuid4(),
                name="Test API Key",
                hashed_key=api_key_hashed,
                scope=api_key_scope,
                created_by=user_id,
                expires_at=None,
                created_at=datetime.now(UTC),
                is_active=True,
            )
        )

        response = await use_case.execute(GetCurrentUserUseCaseRequest(token=str(api_key_plain)))

        assert response.user.id == sample_user.id
        assert response.auth_method == AuthMethod.API_KEY
        assert response.api_key_scope == api_key_scope
        assert response.session_expires_at is None

    @pytest.mark.asyncio
    async def test_get_current_user_api_key_owner_missing_is_invalid(
        self,
        use_case: GetCurrentUserUseCase,
        stub_api_key_repository: StubApiKeyRepository,
        stub_uow: StubUnitOfWork,
        sample_user: User,
    ) -> None:
        api_key_plain = PlainApiKey.validate("orphaned_owner_api_key")
        api_key_hashed = StubEncryptionService().hash_api_key(api_key_plain)
        user_id = sample_user.id
        assert user_id is not None
        stub_api_key_repository.add_api_key(
            ApiKey(
                id=uuid.uuid4(),
                name="Orphaned owner key",
                hashed_key=api_key_hashed,
                scope=UserRole.USER,
                created_by=user_id,
                expires_at=None,
                created_at=datetime.now(UTC),
                is_active=True,
            )
        )
        del stub_uow._user._users[user_id]

        with pytest.raises(AppException) as exc:
            await use_case.execute(GetCurrentUserUseCaseRequest(token=str(api_key_plain)))

        assert exc.value.error_code == AuthErrorCode.TOKEN_INVALID

    @pytest.mark.asyncio
    async def test_get_current_user_api_key_rejects_expired_owner(
        self,
        use_case: GetCurrentUserUseCase,
        stub_api_key_repository: StubApiKeyRepository,
        stub_uow: StubUnitOfWork,
        sample_user: User,
    ) -> None:
        api_key_plain = PlainApiKey.validate("expired_owner_api_key")
        api_key_hashed = StubEncryptionService().hash_api_key(api_key_plain)
        user_id = sample_user.id
        assert user_id is not None
        stub_uow._database_clock.now = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
        sample_user.expires_at = stub_uow._database_clock.now
        stub_api_key_repository.add_api_key(
            ApiKey(
                id=uuid.uuid4(),
                name="Expired owner key",
                hashed_key=api_key_hashed,
                scope=UserRole.USER,
                created_by=user_id,
                expires_at=None,
                created_at=datetime.now(UTC),
                is_active=True,
            )
        )

        with pytest.raises(AppException) as exc:
            await use_case.execute(GetCurrentUserUseCaseRequest(token=str(api_key_plain)))

        assert exc.value.error_code == AuthErrorCode.USER_INACTIVE

    @pytest.mark.asyncio
    async def test_get_current_user_cookie_source_does_not_accept_api_key(
        self,
        use_case: GetCurrentUserUseCase,
        stub_api_key_domain_service: ApiKeyDomainService,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        async def fail_if_api_key_auth_is_called(self: ApiKeyDomainService, provided_key: str) -> None:
            pytest.fail(f"Cookie credential must not use API key auth: {provided_key}")

        monkeypatch.setattr(
            stub_api_key_domain_service,
            "authenticate_api_key",
            MethodType(fail_if_api_key_auth_is_called, stub_api_key_domain_service),
        )

        with pytest.raises(AppException) as exc:
            await use_case.execute(
                GetCurrentUserUseCaseRequest(
                    token="valid_api_key_123",
                    credential_source=AuthCredentialSource.COOKIE,
                )
            )

        assert exc.value.error_code == AuthErrorCode.TOKEN_INVALID

    @pytest.mark.asyncio
    async def test_get_current_user_api_key_service_error_wrapped(
        self,
        use_case: GetCurrentUserUseCase,
        stub_api_key_domain_service: ApiKeyDomainService,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        async def failing_authenticate(self: ApiKeyDomainService, provided_key: str) -> None:
            raise AppException(AuthErrorCode.API_KEY_INVALID, "api key failure")

        monkeypatch.setattr(
            stub_api_key_domain_service,
            "authenticate_api_key",
            MethodType(failing_authenticate, stub_api_key_domain_service),
        )

        with pytest.raises(AppException) as exc:
            await use_case.execute(GetCurrentUserUseCaseRequest(token="invalid_format_token"))

        assert exc.value.error_code == AuthErrorCode.TOKEN_INVALID
        assert "api key failure" in str(exc.value)
