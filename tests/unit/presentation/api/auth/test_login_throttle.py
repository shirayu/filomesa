"""Login-specific HTTP throttling contract tests."""

from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from starlette.responses import Response

from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.local_credential_repository import LocalCredentialAuthenticationQueryInterface
from filomesa.domain.services.login_admission import LoginAttemptCompletion, LoginAttemptOutcome
from filomesa.domain.services.password_service import PasswordDomainService
from filomesa.infrastructure.security.login_admission import InProcessLoginAdmission
from filomesa.presentation.api import session_auth
from filomesa.usecase.auth import AuthenticateUserUseCase, IssueBrowserSessionUseCase
from tests.unit.presentation.api.auth.test_session_auth import _make_request, _mock_settings


@pytest.mark.asyncio
async def test_login_throttle_returns_retry_after_without_setting_cookies() -> None:
    mock_usecase = AsyncMock(spec=AuthenticateUserUseCase)
    mock_usecase.execute.side_effect = AppException(AuthErrorCode.LOGIN_THROTTLED, headers={"Retry-After": "4"})
    form = OAuth2PasswordRequestForm(username="alice", password="password", scope="")
    response = Response()

    with pytest.raises(HTTPException) as exc_info:
        await session_auth.login(
            response=response,
            request=_make_request(),
            form_data=form,
            authenticate_user_usecase=mock_usecase,
            settings=_mock_settings(),
        )

    assert exc_info.value.status_code == status.HTTP_429_TOO_MANY_REQUESTS
    assert exc_info.value.headers == {"Retry-After": "4"}
    assert response.headers.getlist("set-cookie") == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("username", "password"),
    [("x" * 51, "password"), ("alice", "x" * 129)],
)
async def test_oversized_login_credentials_return_invalid_credentials_without_admission(
    username: str,
    password: str,
) -> None:
    admission = InProcessLoginAdmission()
    credentials = AsyncMock(spec=LocalCredentialAuthenticationQueryInterface)
    password_service = AsyncMock(spec=PasswordDomainService)
    session_issuer = AsyncMock(spec=IssueBrowserSessionUseCase)
    usecase = AuthenticateUserUseCase(credentials, password_service, session_issuer, admission, "dummy-hash")
    response = Response()

    with pytest.raises(HTTPException) as exc_info:
        await session_auth.login(
            response=response,
            request=_make_request(),
            form_data=OAuth2PasswordRequestForm(username=username, password=password, scope=""),
            authenticate_user_usecase=usecase,
            settings=_mock_settings(),
        )

    assert exc_info.value.status_code == status.HTTP_401_UNAUTHORIZED
    assert admission._entries == {}
    credentials.get_user_with_password_hash.assert_not_awaited()
    password_service.authenticate_password.assert_not_awaited()
    session_issuer.execute.assert_not_awaited()
    assert response.headers.getlist("set-cookie") == []


@pytest.mark.asyncio
@pytest.mark.parametrize("rejection", ["delay", "same-name contention", "capacity"])
async def test_login_admission_rejections_reach_api_without_credential_or_session_work(rejection: str) -> None:
    now = [100.0]
    admission = InProcessLoginAdmission(clock=lambda: now[0], max_entries=1)

    if rejection == "delay":
        for _ in range(6):
            reservation = admission.reserve("alice").reservation
            assert reservation is not None
            admission.complete(
                LoginAttemptCompletion(reservation=reservation, outcome=LoginAttemptOutcome.CREDENTIAL_FAILURE)
            )
    elif rejection == "same-name contention":
        assert admission.reserve("alice").reservation is not None
    else:
        assert admission.reserve("occupied").reservation is not None

    credentials = AsyncMock(spec=LocalCredentialAuthenticationQueryInterface)
    password_service = AsyncMock(spec=PasswordDomainService)
    session_issuer = AsyncMock(spec=IssueBrowserSessionUseCase)
    usecase = AuthenticateUserUseCase(credentials, password_service, session_issuer, admission, "dummy-hash")
    response = Response()

    with pytest.raises(HTTPException) as exc_info:
        await session_auth.login(
            response=response,
            request=_make_request(),
            form_data=OAuth2PasswordRequestForm(username="alice", password="password", scope=""),
            authenticate_user_usecase=usecase,
            settings=_mock_settings(),
        )

    assert exc_info.value.status_code == status.HTTP_429_TOO_MANY_REQUESTS
    assert exc_info.value.headers == {"Retry-After": "1"}
    credentials.get_user_with_password_hash.assert_not_awaited()
    password_service.authenticate_password.assert_not_awaited()
    session_issuer.execute.assert_not_awaited()
    assert response.headers.getlist("set-cookie") == []
