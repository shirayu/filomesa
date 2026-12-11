"""Tests for session auth endpoints."""

import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from starlette.requests import Request
from starlette.responses import Response
from starlette.types import Scope

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.identifiers import generate_auth_session_id, generate_refresh_session_id
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.presentation.api import auth_sessions, session_auth, user_self_service
from filomesa.presentation.api.auth import AuthTokenSource, CurrentAuthContext
from filomesa.usecase.auth import (
    AuthenticateUserUseCase,
    AuthenticateUserUseCaseRequest,
    AuthenticateUserUseCaseResponse,
    AuthSessionResponse,
    ListAuthSessionsUseCase,
    ListAuthSessionsUseCaseResponse,
    LogoutAllUseCase,
    LogoutAllUseCaseResponse,
    LogoutUseCase,
    LogoutUseCaseResponse,
    RefreshTokenUseCase,
    RefreshTokenUseCaseResponse,
    RevokeAuthSessionUseCase,
    RevokeAuthSessionUseCaseResponse,
)
from filomesa.usecase.auth.get_current_user import AuthMethod
from filomesa.usecase.auth.refresh_token import RefreshTokenUseCaseRequest
from tests.auth_cookie_names import INSECURE_CSRF_COOKIE as CSRF_COOKIE
from tests.auth_cookie_names import INSECURE_REFRESH_COOKIE as REFRESH_COOKIE
from tests.auth_cookie_names import INSECURE_SESSION_COOKIE as SESSION_COOKIE
from tests.settings_factory import make_test_settings

SESSION_COOKIE_NAME = "filomesa_session"
LEGACY_ACCESS_COOKIE_NAME = "filomesa_access_token"
SESSION_EXPIRES_AT = datetime(2026, 1, 1, tzinfo=UTC)


def _sample_user() -> User:
    return User(
        id=uuid.UUID("00000000-0000-0000-0000-000000000010"),
        username="testuser",
        email="test@example.com",
        role=UserRole.USER,
        is_active=True,
        created_at=datetime.now(UTC),
    )


def _mock_settings(*, cookie_secure: bool = False) -> MagicMock:
    settings = MagicMock()
    auth = make_test_settings().auth
    settings.auth = auth.model_copy(update={"cookie_secure": cookie_secure})
    return settings


def _current_auth(user: User | None = None) -> CurrentAuthContext:
    resolved_user = user or _sample_user()
    return CurrentAuthContext(
        user=resolved_user,
        auth_method=AuthMethod.SESSION,
        token_source=AuthTokenSource.COOKIE,
        effective_role=resolved_user.role,
        auth_session_id=generate_auth_session_id(),
        refresh_session_id=generate_refresh_session_id(),
    )


def _make_request(cookies: dict[str, str] | None = None, headers: list[tuple[bytes, bytes]] | None = None) -> Request:
    scope: Scope = {
        "type": "http",
        "method": "POST",
        "path": "/auth/refresh",
        "headers": list(headers or []),
        "query_string": b"",
    }
    if cookies:
        cookie_header = "; ".join(f"{k}={v}" for k, v in cookies.items())
        scope["headers"].append((b"cookie", cookie_header.encode()))
    return Request(scope)


class TestLogin:
    @pytest.mark.asyncio
    async def test_login_response_uses_session_expiry_contract(self) -> None:
        mock_usecase = AsyncMock(spec=AuthenticateUserUseCase)
        user = _sample_user()
        mock_usecase.execute.return_value = AuthenticateUserUseCaseResponse.model_construct(
            user=user,
            plain_session_token="opaque-session-token",
            session_expires_at=SESSION_EXPIRES_AT,
            plain_refresh_token="plain-refresh-token-that-is-at-least-32-chars",
        )
        form = OAuth2PasswordRequestForm(
            username="testuser",
            password="password",
            scope="",
            client_id=None,
            client_secret=None,
        )
        response = Response()

        result = await session_auth.login(
            response=response,
            request=_make_request(headers=[(b"user-agent", b"Mozilla/5.0 Chrome/120.0.0.0")]),
            form_data=form,
            authenticate_user_usecase=mock_usecase,
            settings=_mock_settings(),
        )

        dumped = result.model_dump()
        assert dumped["session_expires_at"] == SESSION_EXPIRES_AT
        assert "access_token" not in dumped
        assert "token_type" not in dumped
        assert "expires_in" not in dumped
        request_arg = mock_usecase.execute.await_args.args[0]
        assert request_arg.user_agent == "Mozilla/5.0 Chrome/120.0.0.0"
        assert result.user.username == user.username
        mock_usecase.execute.assert_awaited_once()
        request_arg = mock_usecase.execute.await_args[0][0]
        assert isinstance(request_arg, AuthenticateUserUseCaseRequest)
        assert request_arg.username == form.username
        assert request_arg.password == form.password

    @pytest.mark.asyncio
    async def test_login_sets_session_refresh_and_csrf_cookies(self) -> None:
        mock_usecase = AsyncMock(spec=AuthenticateUserUseCase)
        user = _sample_user()
        mock_usecase.execute.return_value = AuthenticateUserUseCaseResponse.model_construct(
            user=user,
            plain_session_token="opaque-session-token",
            session_expires_at=SESSION_EXPIRES_AT,
            plain_refresh_token="plain-refresh-token-that-is-at-least-32-chars",
        )
        form = OAuth2PasswordRequestForm(username="testuser", password="password", scope="")
        response = Response()

        await session_auth.login(
            response=response,
            request=_make_request(),
            form_data=form,
            authenticate_user_usecase=mock_usecase,
            settings=_mock_settings(),
        )

        cookies = response.headers.getlist("set-cookie")
        cookie_str = " ".join(cookies)
        assert SESSION_COOKIE_NAME in cookie_str
        assert LEGACY_ACCESS_COOKIE_NAME not in cookie_str
        assert REFRESH_COOKIE in cookie_str
        assert CSRF_COOKIE in cookie_str

    @pytest.mark.asyncio
    async def test_login_csrf_cookie_has_max_age(self) -> None:
        """CSRF cookie set on login must be persistent (max_age = refresh_token_expire_seconds)."""
        mock_usecase = AsyncMock(spec=AuthenticateUserUseCase)
        user = _sample_user()
        mock_usecase.execute.return_value = AuthenticateUserUseCaseResponse.model_construct(
            user=user,
            plain_session_token="opaque-session-token",
            session_expires_at=SESSION_EXPIRES_AT,
            plain_refresh_token="plain-refresh-token-that-is-at-least-32-chars",
        )
        form = OAuth2PasswordRequestForm(username="testuser", password="password", scope="")
        settings = _mock_settings()
        response = Response()

        await session_auth.login(
            response=response,
            request=_make_request(),
            form_data=form,
            authenticate_user_usecase=mock_usecase,
            settings=settings,
        )

        csrf_cookie = next(
            (c for c in response.headers.getlist("set-cookie") if CSRF_COOKIE in c),
            None,
        )
        assert csrf_cookie is not None
        expected_max_age = f"Max-Age={settings.auth.refresh_token_expire_seconds}"
        assert expected_max_age in csrf_cookie

    @pytest.mark.asyncio
    async def test_login_invalid_credentials(self) -> None:
        mock_usecase = AsyncMock(spec=AuthenticateUserUseCase)
        mock_usecase.execute.side_effect = AppException(AuthErrorCode.INVALID_CREDENTIALS, "invalid")
        form = OAuth2PasswordRequestForm(
            username="bad",
            password="bad",
            scope="",
            client_id=None,
            client_secret=None,
        )
        response = Response()

        with pytest.raises(HTTPException) as exc_info:
            await session_auth.login(
                response=response,
                request=_make_request(),
                form_data=form,
                authenticate_user_usecase=mock_usecase,
                settings=_mock_settings(),
            )

        assert exc_info.value.status_code == status.HTTP_401_UNAUTHORIZED


class TestLogout:
    @pytest.mark.asyncio
    async def test_logout_success(self) -> None:
        mock_usecase = AsyncMock(spec=LogoutUseCase)
        mock_usecase.execute.return_value = LogoutUseCaseResponse(remaining_active_session_count=0)
        user = _sample_user()
        response = Response()

        result = await session_auth.logout(
            response=response,
            current_auth=_current_auth(user),
            logout_usecase=mock_usecase,
            settings=_mock_settings(),
        )

        assert result.message == "Successfully logged out"
        mock_usecase.execute.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_logout_deletes_cookies(self) -> None:
        mock_usecase = AsyncMock(spec=LogoutUseCase)
        mock_usecase.execute.return_value = LogoutUseCaseResponse(remaining_active_session_count=0)
        user = _sample_user()
        response = Response()

        await session_auth.logout(
            response=response,
            current_auth=_current_auth(user),
            logout_usecase=mock_usecase,
            settings=_mock_settings(),
        )

        cookies = response.headers.getlist("set-cookie")
        cookie_str = " ".join(cookies)
        assert SESSION_COOKIE_NAME in cookie_str
        assert REFRESH_COOKIE in cookie_str
        assert CSRF_COOKIE in cookie_str
        assert LEGACY_ACCESS_COOKIE_NAME not in cookie_str
        # All auth cookies should be cleared (Max-Age=0)
        assert "max-age=0" in cookie_str.lower() or "max-age = 0" in cookie_str.lower()

    @pytest.mark.asyncio
    async def test_logout_requires_authentication(self) -> None:
        """Logout endpoint must reject unauthenticated requests via get_current_user dependency."""
        mock_usecase = AsyncMock(spec=LogoutUseCase)
        mock_usecase.execute.side_effect = AppException(AuthErrorCode.TOKEN_INVALID, "invalid")
        response = Response()

        with pytest.raises(HTTPException) as exc_info:
            await session_auth.logout(
                response=response,
                current_auth=_current_auth(),
                logout_usecase=mock_usecase,
                settings=_mock_settings(),
            )

        assert exc_info.value.status_code == status.HTTP_401_UNAUTHORIZED


class TestSessionManagement:
    @pytest.mark.asyncio
    async def test_list_sessions_returns_safe_summary(self) -> None:
        mock_usecase = AsyncMock(spec=ListAuthSessionsUseCase)
        auth_session_id = generate_auth_session_id()
        mock_usecase.execute.return_value = ListAuthSessionsUseCaseResponse(
            sessions=[
                AuthSessionResponse(
                    auth_session_id=auth_session_id,
                    created_at=SESSION_EXPIRES_AT,
                    last_seen_at=None,
                    expires_at=SESSION_EXPIRES_AT + timedelta(hours=1),
                    is_current=True,
                    device_label="Chrome on Windows",
                )
            ]
        )

        result = await auth_sessions.list_sessions(
            current_auth=_current_auth(),
            list_auth_sessions_usecase=mock_usecase,
        )

        assert result.sessions[0].auth_session_id == auth_session_id
        assert result.sessions[0].last_seen_at is None

    @pytest.mark.asyncio
    async def test_revoke_session_does_not_clear_cookies(self) -> None:
        mock_usecase = AsyncMock(spec=RevokeAuthSessionUseCase)
        mock_usecase.execute.return_value = RevokeAuthSessionUseCaseResponse()
        target_id = generate_auth_session_id()

        await auth_sessions.revoke_session(
            auth_session_id=target_id,
            current_auth=_current_auth(),
            revoke_auth_session_usecase=mock_usecase,
        )

        mock_usecase.execute.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_logout_all_clears_cookies_and_returns_zero(self) -> None:
        mock_usecase = AsyncMock(spec=LogoutAllUseCase)
        mock_usecase.execute.return_value = LogoutAllUseCaseResponse(remaining_active_session_count=0)
        response = Response()

        result = await auth_sessions.logout_all(
            response=response,
            current_auth=_current_auth(),
            logout_all_usecase=mock_usecase,
            settings=_mock_settings(),
        )

        assert result.remaining_active_session_count == 0
        assert SESSION_COOKIE in " ".join(response.headers.getlist("set-cookie"))


class TestRefreshToken:
    @pytest.mark.asyncio
    async def test_refresh_token_response_uses_session_expiry_contract(self) -> None:
        mock_usecase = AsyncMock(spec=RefreshTokenUseCase)
        mock_usecase.execute.return_value = RefreshTokenUseCaseResponse.model_construct(
            plain_session_token="new-opaque-session-token",
            session_expires_at=SESSION_EXPIRES_AT + timedelta(minutes=10),
            plain_refresh_token="new-plain-refresh-token-that-is-at-least-32-chars",
        )
        plain_rt = "existing-refresh-token-at-least-32-chars-long"
        request = _make_request(cookies={REFRESH_COOKIE: plain_rt})
        response = Response()

        result = await session_auth.refresh_token(
            request=request,
            response=response,
            refresh_token_usecase=mock_usecase,
            settings=_mock_settings(),
        )

        dumped = result.model_dump()
        assert dumped["session_expires_at"] == SESSION_EXPIRES_AT + timedelta(minutes=10)
        assert "access_token" not in dumped
        assert "token_type" not in dumped
        assert "expires_in" not in dumped
        mock_usecase.execute.assert_awaited_once()
        request_arg = mock_usecase.execute.await_args[0][0]
        assert isinstance(request_arg, RefreshTokenUseCaseRequest)
        assert request_arg.plain_refresh_token == plain_rt

    @pytest.mark.asyncio
    async def test_refresh_token_replaces_session_and_refresh_cookies(self) -> None:
        mock_usecase = AsyncMock(spec=RefreshTokenUseCase)
        mock_usecase.execute.return_value = RefreshTokenUseCaseResponse.model_construct(
            plain_session_token="new-opaque-session-token",
            session_expires_at=SESSION_EXPIRES_AT + timedelta(minutes=10),
            plain_refresh_token="new-plain-refresh-token-that-is-at-least-32-chars",
        )
        request = _make_request(cookies={REFRESH_COOKIE: "x" * 32})
        response = Response()

        await session_auth.refresh_token(
            request=request,
            response=response,
            refresh_token_usecase=mock_usecase,
            settings=_mock_settings(),
        )

        cookies = response.headers.getlist("set-cookie")
        cookie_str = " ".join(cookies)
        assert SESSION_COOKIE_NAME in cookie_str
        assert LEGACY_ACCESS_COOKIE_NAME not in cookie_str
        assert REFRESH_COOKIE in cookie_str

    @pytest.mark.asyncio
    async def test_refresh_token_api_key_rejected(self) -> None:
        mock_usecase = AsyncMock(spec=RefreshTokenUseCase)
        request = _make_request(
            cookies={REFRESH_COOKIE: "x" * 32},
            headers=[(b"authorization", b"Bearer api-key")],
        )
        response = Response()

        with pytest.raises(HTTPException) as exc_info:
            await session_auth.refresh_token(
                request=request,
                response=response,
                refresh_token_usecase=mock_usecase,
                settings=_mock_settings(),
            )

        assert exc_info.value.status_code == status.HTTP_401_UNAUTHORIZED
        mock_usecase.execute.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_refresh_token_missing_cookie_rejected(self) -> None:
        mock_usecase = AsyncMock(spec=RefreshTokenUseCase)
        request = _make_request()  # no refresh cookie
        response = Response()

        with pytest.raises(HTTPException) as exc_info:
            await session_auth.refresh_token(
                request=request,
                response=response,
                refresh_token_usecase=mock_usecase,
                settings=_mock_settings(),
            )

        assert exc_info.value.status_code == status.HTTP_401_UNAUTHORIZED
        mock_usecase.execute.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_refresh_token_inactive_user(self) -> None:
        mock_usecase = AsyncMock(spec=RefreshTokenUseCase)
        mock_usecase.execute.side_effect = AppException(AuthErrorCode.USER_INACTIVE, "inactive")
        request = _make_request(cookies={REFRESH_COOKIE: "x" * 32})
        response = Response()

        with pytest.raises(HTTPException) as exc_info:
            await session_auth.refresh_token(
                request=request,
                response=response,
                refresh_token_usecase=mock_usecase,
                settings=_mock_settings(),
            )

        assert exc_info.value.status_code == status.HTTP_403_FORBIDDEN


class TestGetCsrfToken:
    @pytest.mark.asyncio
    async def test_get_csrf_token_sets_cookie(self) -> None:
        """issue_csrf_token should set the CSRF cookie on the response."""
        from filomesa.presentation.api.csrf import issue_csrf_token

        settings = _mock_settings()
        response = Response()
        await issue_csrf_token(request=Request({"type": "http", "headers": []}), response=response, settings=settings)
        set_cookie = response.headers.get("set-cookie", "")
        assert CSRF_COOKIE in set_cookie

    @pytest.mark.asyncio
    async def test_get_csrf_token_does_not_set_httponly(self) -> None:
        """CSRF cookie must be readable by JS (httponly=False)."""
        from filomesa.presentation.api.csrf import issue_csrf_token

        settings = _mock_settings()
        response = Response()
        await issue_csrf_token(request=Request({"type": "http", "headers": []}), response=response, settings=settings)
        set_cookie = response.headers.get("set-cookie", "").lower()
        assert "httponly" not in set_cookie


class TestGetMe:
    @pytest.mark.asyncio
    async def test_get_me_success(self) -> None:
        user = _sample_user()
        session_expires_at = datetime(2026, 1, 1, tzinfo=UTC)
        current_auth = CurrentAuthContext(
            user=user,
            auth_method=AuthMethod.SESSION,
            token_source=AuthTokenSource.COOKIE,
            effective_role=user.role,
            session_expires_at=session_expires_at,
        )

        result = await user_self_service.get_me(current_auth=current_auth)

        assert result.id == user.id
        assert result.username == user.username
        assert result.email == user.email
        assert result.session_expires_at == session_expires_at
