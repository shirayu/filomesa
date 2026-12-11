"""Tests for local password authentication and common session issuer handoff."""

import asyncio
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.local_credential_repository import LocalCredentialAuthenticationQueryInterface
from filomesa.domain.services.login_admission import LoginAttemptCompletion, LoginAttemptOutcome
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.infrastructure.security.login_admission import InProcessLoginAdmission
from filomesa.usecase.auth.authenticate_user import (
    AuthenticateUserUseCase,
    AuthenticateUserUseCaseRequest,
    AuthenticateUserUseCaseResponse,
)
from filomesa.usecase.auth.issue_browser_session import (
    IssueBrowserSessionUseCase,
    IssueBrowserSessionUseCaseRequest,
    IssueBrowserSessionUseCaseResponse,
)
from tests.unit.stubs.domain_services import create_stub_password_domain_service
from tests.unit.stubs.user_repositories import StubLocalCredentialRepository, StubUserRepository


@pytest.fixture
def user() -> User:
    return User(
        id=uuid4(),
        username="testuser",
        email="test@example.com",
        role=UserRole.USER,
        created_at=datetime.now(UTC),
    )


@pytest.fixture
def setup_authentication(user: User) -> tuple[AuthenticateUserUseCase, StubLocalCredentialRepository, MagicMock, User]:
    users = StubUserRepository()
    users.add_user(user, "hashed_password123")
    credentials = StubLocalCredentialRepository(users)
    password_service = create_stub_password_domain_service()
    issuer = MagicMock(spec=IssueBrowserSessionUseCase)

    async def issue_session(request: IssueBrowserSessionUseCaseRequest) -> IssueBrowserSessionUseCaseResponse:
        del request
        raise AssertionError("AsyncMock spec callable")

    issuer.execute = AsyncMock(
        spec=issue_session,
        return_value=IssueBrowserSessionUseCaseResponse(
            user=user,
            plain_session_token="session-token",
            session_expires_at=datetime.now(UTC) + timedelta(hours=1),
            plain_refresh_token="refresh-token",
        ),
    )
    use_case = AuthenticateUserUseCase(credentials, password_service, issuer, InProcessLoginAdmission(), "hashed_dummy")
    return use_case, credentials, issuer, user


@pytest.mark.asyncio
async def test_valid_local_password_hands_verified_user_to_common_issuer(
    setup_authentication: tuple[AuthenticateUserUseCase, StubLocalCredentialRepository, MagicMock, User],
) -> None:
    use_case, _credentials, issuer, user = setup_authentication
    verify = AsyncMock(
        spec=use_case._password_service.authenticate_password, wraps=use_case._password_service.authenticate_password
    )
    use_case._password_service.authenticate_password = verify
    result = await use_case.execute(
        AuthenticateUserUseCaseRequest(username="testuser", password="password123", user_agent="browser")
    )

    assert isinstance(result, AuthenticateUserUseCaseResponse)
    assert result.user.id == user.id
    assert result.plain_session_token == "session-token"
    assert result.plain_refresh_token == "refresh-token"
    verify.assert_awaited_once_with("password123", "hashed_password123")
    assert user.id is not None
    issuer.execute.assert_awaited_once_with(IssueBrowserSessionUseCaseRequest(user_id=user.id, user_agent="browser"))


@pytest.mark.asyncio
async def test_missing_local_credential_is_rejected(
    setup_authentication: tuple[AuthenticateUserUseCase, StubLocalCredentialRepository, MagicMock, User],
) -> None:
    use_case, _credentials, _issuer, _user = setup_authentication
    with pytest.raises(AppException) as exc_info:
        await use_case.execute(AuthenticateUserUseCaseRequest(username="missing", password="password123"))
    assert exc_info.value.error_code == AuthErrorCode.INVALID_CREDENTIALS


@pytest.mark.asyncio
async def test_invalid_password_does_not_issue_a_session(
    setup_authentication: tuple[AuthenticateUserUseCase, StubLocalCredentialRepository, MagicMock, User],
) -> None:
    use_case, _credentials, issuer, _user = setup_authentication
    with pytest.raises(AppException) as exc_info:
        await use_case.execute(AuthenticateUserUseCaseRequest(username="testuser", password="wrong"))
    assert exc_info.value.error_code == AuthErrorCode.INVALID_CREDENTIALS
    issuer.execute.assert_not_awaited()


@pytest.mark.asyncio
async def test_verified_credential_without_user_id_is_rejected(
    setup_authentication: tuple[AuthenticateUserUseCase, StubLocalCredentialRepository, MagicMock, User],
) -> None:
    use_case, credentials, issuer, _user = setup_authentication
    credentials.get_user_with_password_hash = AsyncMock(
        spec=LocalCredentialAuthenticationQueryInterface,
        return_value=(User(username="missing-id"), "hashed_password123"),
    )

    with pytest.raises(AppException) as exc_info:
        await use_case.execute(AuthenticateUserUseCaseRequest(username="missing-id", password="password123"))

    assert exc_info.value.error_code == AuthErrorCode.USER_ID_MISSING
    issuer.execute.assert_not_awaited()


@pytest.mark.asyncio
async def test_missing_user_performs_one_dummy_hash_verification(
    setup_authentication: tuple[AuthenticateUserUseCase, StubLocalCredentialRepository, MagicMock, User],
) -> None:
    use_case, _credentials, issuer, _user = setup_authentication
    verify = AsyncMock(spec=use_case._password_service.authenticate_password, return_value=False)
    use_case._password_service.authenticate_password = verify

    with pytest.raises(AppException) as exc_info:
        await use_case.execute(AuthenticateUserUseCaseRequest(username="missing", password="supplied"))

    assert exc_info.value.error_code == AuthErrorCode.INVALID_CREDENTIALS
    verify.assert_awaited_once_with("supplied", "hashed_dummy")
    issuer.execute.assert_not_awaited()


@pytest.mark.asyncio
async def test_operational_failure_releases_reservation_without_adding_credential_failure(
    setup_authentication: tuple[AuthenticateUserUseCase, StubLocalCredentialRepository, MagicMock, User],
) -> None:
    use_case, _credentials, _issuer, _user = setup_authentication
    authenticate_password = use_case._password_service.authenticate_password
    use_case._password_service.authenticate_password = AsyncMock(
        spec=authenticate_password,
        side_effect=AppException(AuthErrorCode.PASSWORD_SERVICE_BUSY),
    )

    with pytest.raises(AppException) as exc_info:
        await use_case.execute(AuthenticateUserUseCaseRequest(username="testuser", password="password123"))
    assert exc_info.value.error_code == AuthErrorCode.PASSWORD_SERVICE_BUSY

    # Operational failures release the active slot and preserve the previous penalty.
    use_case._password_service.authenticate_password = AsyncMock(spec=authenticate_password, return_value=True)
    await use_case.execute(AuthenticateUserUseCaseRequest(username="testuser", password="password123"))


@pytest.mark.asyncio
async def test_cancellation_releases_same_username_reservation(
    setup_authentication: tuple[AuthenticateUserUseCase, StubLocalCredentialRepository, MagicMock, User],
) -> None:
    use_case, credentials, _issuer, _user = setup_authentication
    entered = asyncio.Event()
    release = asyncio.Event()

    async def blocked_lookup(username: str) -> tuple[User, str] | None:
        del username
        entered.set()
        await release.wait()
        return None

    credentials.get_user_with_password_hash = blocked_lookup
    task = asyncio.create_task(
        use_case.execute(AuthenticateUserUseCaseRequest(username="cancel-me", password="password123"))
    )
    await entered.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    credentials.get_user_with_password_hash = AsyncMock(
        spec=LocalCredentialAuthenticationQueryInterface.get_user_with_password_hash, return_value=None
    )
    with pytest.raises(AppException) as exc_info:
        await use_case.execute(AuthenticateUserUseCaseRequest(username="cancel-me", password="password123"))
    assert exc_info.value.error_code == AuthErrorCode.INVALID_CREDENTIALS


@pytest.mark.asyncio
async def test_rejected_admission_skips_credential_query_and_password_verification(
    setup_authentication: tuple[AuthenticateUserUseCase, StubLocalCredentialRepository, MagicMock, User],
) -> None:
    use_case, credentials, issuer, _user = setup_authentication
    admission = InProcessLoginAdmission()
    active = admission.reserve("testuser").reservation
    assert active is not None
    use_case._login_admission = admission
    credential_lookup = credentials.get_user_with_password_hash
    lookup = AsyncMock(spec=credential_lookup, wraps=credential_lookup)
    credentials.get_user_with_password_hash = lookup
    verify = AsyncMock(spec=use_case._password_service.authenticate_password)
    use_case._password_service.authenticate_password = verify

    with pytest.raises(AppException) as exc_info:
        await use_case.execute(AuthenticateUserUseCaseRequest(username="testuser", password="password123"))

    assert exc_info.value.error_code == AuthErrorCode.LOGIN_THROTTLED
    assert exc_info.value.headers == {"Retry-After": "1"}
    lookup.assert_not_awaited()
    verify.assert_not_awaited()
    issuer.execute.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("username", "password"),
    [("x" * 51, "password123"), ("testuser", "x" * 129)],
)
async def test_oversized_credentials_are_rejected_before_login_admission(
    setup_authentication: tuple[AuthenticateUserUseCase, StubLocalCredentialRepository, MagicMock, User],
    username: str,
    password: str,
) -> None:
    use_case, credentials, issuer, _user = setup_authentication
    admission = InProcessLoginAdmission()
    use_case._login_admission = admission
    credential_lookup = AsyncMock(
        spec=LocalCredentialAuthenticationQueryInterface.get_user_with_password_hash,
        wraps=credentials.get_user_with_password_hash,
    )
    credentials.get_user_with_password_hash = credential_lookup
    verify = AsyncMock(spec=use_case._password_service.authenticate_password)
    use_case._password_service.authenticate_password = verify

    with pytest.raises(AppException) as exc_info:
        await use_case.execute(AuthenticateUserUseCaseRequest(username=username, password=password))

    assert exc_info.value.error_code == AuthErrorCode.INVALID_CREDENTIALS
    assert admission._entries == {}
    credential_lookup.assert_not_awaited()
    verify.assert_not_awaited()
    issuer.execute.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("username", "password"),
    [("x" * 50, "password123"), ("testuser", "x" * 128)],
)
async def test_credentials_at_maximum_lengths_follow_normal_admission_path(
    setup_authentication: tuple[AuthenticateUserUseCase, StubLocalCredentialRepository, MagicMock, User],
    username: str,
    password: str,
) -> None:
    use_case, credentials, _issuer, _user = setup_authentication
    admission = InProcessLoginAdmission()
    use_case._login_admission = admission
    credential_lookup = AsyncMock(
        spec=LocalCredentialAuthenticationQueryInterface.get_user_with_password_hash,
        wraps=credentials.get_user_with_password_hash,
    )
    credentials.get_user_with_password_hash = credential_lookup

    with pytest.raises(AppException) as exc_info:
        await use_case.execute(AuthenticateUserUseCaseRequest(username=username, password=password))

    assert exc_info.value.error_code == AuthErrorCode.INVALID_CREDENTIALS
    assert credential_lookup.await_count == 1
    assert admission._entries


@pytest.mark.asyncio
@pytest.mark.parametrize("first_attempt_succeeds", [True, False])
async def test_concurrent_same_username_attempts_are_serialized_and_completion_controls_penalty(
    setup_authentication: tuple[AuthenticateUserUseCase, StubLocalCredentialRepository, MagicMock, User],
    first_attempt_succeeds: bool,
) -> None:
    use_case, credentials, issuer, _user = setup_authentication
    admission = InProcessLoginAdmission()
    for _ in range(5):
        reservation = admission.reserve("testuser").reservation
        assert reservation is not None
        admission.complete(
            LoginAttemptCompletion(reservation=reservation, outcome=LoginAttemptOutcome.CREDENTIAL_FAILURE)
        )
    use_case._login_admission = admission

    lookup_entered = asyncio.Event()
    release_lookup = asyncio.Event()
    lookup_calls: list[str] = []

    async def blocked_lookup(username: str) -> tuple[User, str]:
        lookup_calls.append(username)
        lookup_entered.set()
        await release_lookup.wait()
        return _user, "hashed_password123"

    credentials.get_user_with_password_hash = blocked_lookup
    authenticate_password = use_case._password_service.authenticate_password
    verify = AsyncMock(spec=authenticate_password, side_effect=[first_attempt_succeeds, True])
    use_case._password_service.authenticate_password = verify

    first_attempt = asyncio.create_task(
        use_case.execute(AuthenticateUserUseCaseRequest(username="testuser", password="password123"))
    )
    await asyncio.wait_for(lookup_entered.wait(), timeout=5)
    competing_attempt = asyncio.create_task(
        use_case.execute(AuthenticateUserUseCaseRequest(username="testuser", password="password123"))
    )
    with pytest.raises(AppException) as competing_error:
        await competing_attempt

    assert competing_error.value.error_code == AuthErrorCode.LOGIN_THROTTLED
    assert competing_error.value.headers == {"Retry-After": "1"}
    assert lookup_calls == ["testuser"]
    verify.assert_not_awaited()
    issuer.execute.assert_not_awaited()

    release_lookup.set()
    if first_attempt_succeeds:
        await first_attempt
        await use_case.execute(AuthenticateUserUseCaseRequest(username="testuser", password="password123"))
        assert verify.await_count == 2
        assert issuer.execute.await_count == 2
    else:
        with pytest.raises(AppException) as first_error:
            await first_attempt
        assert first_error.value.error_code == AuthErrorCode.INVALID_CREDENTIALS

        with pytest.raises(AppException) as delayed_error:
            await use_case.execute(AuthenticateUserUseCaseRequest(username="testuser", password="password123"))
        assert delayed_error.value.error_code == AuthErrorCode.LOGIN_THROTTLED
        assert delayed_error.value.headers == {"Retry-After": "1"}
        assert verify.await_count == 1
        issuer.execute.assert_not_awaited()


@pytest.mark.asyncio
async def test_different_usernames_reach_credential_lookup_in_parallel(
    setup_authentication: tuple[AuthenticateUserUseCase, StubLocalCredentialRepository, MagicMock, User],
) -> None:
    use_case, credentials, issuer, _user = setup_authentication
    lookup_names: list[str] = []
    both_lookups_entered = asyncio.Event()
    release_lookups = asyncio.Event()

    async def blocked_lookup(username: str) -> None:
        lookup_names.append(username)
        if len(lookup_names) == 2:
            both_lookups_entered.set()
        await release_lookups.wait()
        return None

    credentials.get_user_with_password_hash = blocked_lookup
    authenticate_password = use_case._password_service.authenticate_password
    verify = AsyncMock(spec=authenticate_password, return_value=False)
    use_case._password_service.authenticate_password = verify

    attempts = [
        asyncio.create_task(use_case.execute(AuthenticateUserUseCaseRequest(username=username, password="password")))
        for username in ("Alice", "Bob")
    ]
    await asyncio.wait_for(both_lookups_entered.wait(), timeout=5)
    assert sorted(lookup_names) == ["Alice", "Bob"]
    release_lookups.set()

    results = await asyncio.gather(*attempts, return_exceptions=True)
    assert all(isinstance(result, AppException) for result in results)
    assert all(
        result.error_code == AuthErrorCode.INVALID_CREDENTIALS for result in results if isinstance(result, AppException)
    )
    assert verify.await_count == 2
    assert all(call.args[1] == "hashed_dummy" for call in verify.await_args_list)
    issuer.execute.assert_not_awaited()
