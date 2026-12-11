"""Tests for get_current_user authentication dependency."""

import uuid
from typing import Any
from unittest.mock import AsyncMock

import pytest
from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.responses import StreamingResponse
from starlette.requests import Request

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.presentation.api.auth import (
    AuthTokenSource,
    get_current_auth_context,
    get_current_browser_session_auth_context,
    get_current_user,
)
from filomesa.presentation.dependencies.infrastructure_dependencies import get_settings
from filomesa.presentation.dependencies.usecase_dependencies import get_get_current_user_usecase
from filomesa.usecase.auth import AuthCredentialSource, GetCurrentUserUseCase, GetCurrentUserUseCaseResponse
from filomesa.usecase.auth.get_current_user import AuthMethod
from tests.auth_cookie_names import SESSION_COOKIE
from tests.factories import make_http_test_client
from tests.settings_factory import make_test_settings

LEGACY_ACCESS_COOKIE_NAME = "filomesa_access_token"
SESSION_COOKIE_NAME = "__Secure-filomesa_session"


def make_request(cookies: dict[str, str] | None = None, authorization: str | None = None) -> Request:
    """Build a minimal Starlette request for dependency unit tests."""
    cookie_header = "; ".join(f"{key}={value}" for key, value in (cookies or {}).items()).encode()
    headers = [(b"cookie", cookie_header)] if cookie_header else []
    if authorization is not None:
        headers.append((b"authorization", authorization.encode()))
    return Request({"type": "http", "method": "GET", "path": "/api/users/me", "headers": headers})


class TestGetCurrentUser:
    """Test cases for get_current_user dependency."""

    @pytest.fixture
    def mock_usecase(self):
        """Mock GetCurrentUserUseCase."""
        return AsyncMock(spec=GetCurrentUserUseCase)

    @pytest.mark.asyncio
    async def test_get_current_user_success_with_bearer_token(self, mock_usecase: AsyncMock, sample_user: User) -> None:
        """Test successful authentication with a bearer token."""
        # Setup
        token = "opaque-bearer-token"
        mock_usecase.execute.return_value = GetCurrentUserUseCaseResponse(user=sample_user)

        # Execute
        context = await get_current_auth_context(
            settings=make_test_settings(),
            request=make_request(),
            token=token,
            get_current_user_usecase=mock_usecase,
        )
        result = await get_current_user(current_auth=context)

        # Verify
        assert result == sample_user
        assert result.id == sample_user.id
        assert result.username == sample_user.username
        assert context.token_source == AuthTokenSource.HEADER
        mock_usecase.execute.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_current_user_success_with_api_key(self, mock_usecase: AsyncMock, sample_user: User) -> None:
        """Test successful authentication with API key."""
        # Setup
        api_key = "ak_test_api_key_value"
        mock_usecase.execute.return_value = GetCurrentUserUseCaseResponse(
            user=sample_user,
            auth_method=AuthMethod.API_KEY,
        )

        # Execute
        context = await get_current_auth_context(
            settings=make_test_settings(),
            request=make_request(),
            token=api_key,
            get_current_user_usecase=mock_usecase,
        )
        result = await get_current_user(current_auth=context)

        # Verify
        assert result == sample_user
        assert context.auth_method == AuthMethod.API_KEY
        assert context.session_expires_at is None
        mock_usecase.execute.assert_called_once()

    @pytest.mark.asyncio
    async def test_browser_session_context_rejects_authorization_before_authentication(
        self, mock_usecase: AsyncMock
    ) -> None:
        request = make_request({SESSION_COOKIE: "cookie-token"}, authorization="Bearer header-token")

        with pytest.raises(HTTPException) as exc_info:
            await get_current_browser_session_auth_context(
                request=request,
                settings=make_test_settings(),
                token="header-token",
                get_current_user_usecase=mock_usecase,
            )

        assert exc_info.value.status_code == status.HTTP_401_UNAUTHORIZED
        assert AuthErrorCode.TOKEN_INVALID in str(exc_info.value.detail)
        mock_usecase.execute.assert_not_called()

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        "response",
        [
            GetCurrentUserUseCaseResponse(user=User.model_construct()),
            GetCurrentUserUseCaseResponse(user=User.model_construct(), auth_method=AuthMethod.API_KEY),
        ],
        ids=["missing-session-id", "non-session-auth-method"],
    )
    async def test_browser_session_context_rejects_non_browser_session_response(
        self, mock_usecase: AsyncMock, response: GetCurrentUserUseCaseResponse
    ) -> None:
        mock_usecase.execute.return_value = response

        with pytest.raises(HTTPException) as exc_info:
            await get_current_browser_session_auth_context(
                request=make_request({SESSION_COOKIE: "cookie-token"}),
                token=None,
                get_current_user_usecase=mock_usecase,
                settings=make_test_settings(),
            )

        assert exc_info.value.status_code == status.HTTP_401_UNAUTHORIZED
        assert AuthErrorCode.TOKEN_INVALID in str(exc_info.value.detail)

    @pytest.mark.asyncio
    async def test_get_current_user_cookie_fallback(self, mock_usecase: AsyncMock, sample_user: User) -> None:
        """Session cookie should be used when Authorization is absent."""
        cookie_token = "cookie_session"
        mock_usecase.execute.return_value = GetCurrentUserUseCaseResponse(user=sample_user)

        context = await get_current_auth_context(
            settings=make_test_settings(),
            request=make_request({SESSION_COOKIE: cookie_token}),
            token=None,
            get_current_user_usecase=mock_usecase,
        )

        assert context.user == sample_user
        assert context.token_source == AuthTokenSource.COOKIE
        called_request = mock_usecase.execute.call_args.args[0]
        assert called_request.token == cookie_token
        assert called_request.credential_source == AuthCredentialSource.COOKIE

    @pytest.mark.asyncio
    async def test_get_current_user_uses_session_cookie_contract(
        self, mock_usecase: AsyncMock, sample_user: User
    ) -> None:
        """The browser credential is the opaque session cookie, not the legacy access cookie."""
        session_token = "opaque-session-token"
        mock_usecase.execute.return_value = GetCurrentUserUseCaseResponse(user=sample_user)

        context = await get_current_auth_context(
            settings=make_test_settings(),
            request=make_request({SESSION_COOKIE_NAME: session_token}),
            token=None,
            get_current_user_usecase=mock_usecase,
        )

        assert context.user == sample_user
        assert context.token_source == AuthTokenSource.COOKIE
        called_request = mock_usecase.execute.call_args.args[0]
        assert called_request.token == session_token
        assert called_request.credential_source == AuthCredentialSource.COOKIE

    @pytest.mark.asyncio
    async def test_get_current_user_rejects_legacy_access_cookie(
        self, mock_usecase: AsyncMock, sample_user: User
    ) -> None:
        """Old access cookies must not authenticate after the session cutover."""
        mock_usecase.execute.return_value = GetCurrentUserUseCaseResponse(user=sample_user)

        with pytest.raises(HTTPException) as exc_info:
            await get_current_auth_context(
                settings=make_test_settings(),
                request=make_request({LEGACY_ACCESS_COOKIE_NAME: "legacy-session"}),
                token=None,
                get_current_user_usecase=mock_usecase,
            )

        assert exc_info.value.status_code == status.HTTP_401_UNAUTHORIZED
        mock_usecase.execute.assert_not_called()

    @pytest.mark.asyncio
    async def test_get_current_user_header_takes_precedence_over_cookie(
        self, mock_usecase: AsyncMock, sample_user: User
    ) -> None:
        """Authorization header should win when both header and cookie are present."""
        header_token = "header_token"
        cookie_token = "cookie_token"
        mock_usecase.execute.return_value = GetCurrentUserUseCaseResponse(user=sample_user)

        context = await get_current_auth_context(
            settings=make_test_settings(),
            request=make_request({SESSION_COOKIE: cookie_token}),
            token=header_token,
            get_current_user_usecase=mock_usecase,
        )

        assert context.token_source == AuthTokenSource.HEADER
        called_request = mock_usecase.execute.call_args.args[0]
        assert called_request.token == header_token
        assert called_request.credential_source == AuthCredentialSource.HEADER

    @pytest.mark.asyncio
    async def test_get_current_user_header_takes_precedence_over_session_cookie(
        self, mock_usecase: AsyncMock, sample_user: User
    ) -> None:
        """API key or bearer header auth stays authoritative over browser session cookies."""
        header_token = "ak_header_token"
        session_token = "opaque-session-token"
        mock_usecase.execute.return_value = GetCurrentUserUseCaseResponse(
            user=sample_user,
            auth_method=AuthMethod.API_KEY,
        )

        context = await get_current_auth_context(
            settings=make_test_settings(),
            request=make_request({SESSION_COOKIE_NAME: session_token}),
            token=header_token,
            get_current_user_usecase=mock_usecase,
        )

        assert context.token_source == AuthTokenSource.HEADER
        assert context.auth_method == AuthMethod.API_KEY
        called_request = mock_usecase.execute.call_args.args[0]
        assert called_request.token == header_token
        assert called_request.credential_source == AuthCredentialSource.HEADER

    @pytest.mark.asyncio
    async def test_get_current_user_no_token_provided(self, mock_usecase: AsyncMock) -> None:
        """Test authentication failure when no token is provided."""
        # Execute and verify
        with pytest.raises(HTTPException) as exc_info:
            await get_current_auth_context(
                request=make_request(),
                token=None,
                get_current_user_usecase=mock_usecase,
                settings=make_test_settings(),
            )

        # Verify
        assert exc_info.value.status_code == status.HTTP_401_UNAUTHORIZED
        assert exc_info.value.headers == {"WWW-Authenticate": "Bearer"}
        mock_usecase.execute.assert_not_called()

    @pytest.mark.asyncio
    async def test_get_current_user_empty_string_token(self, mock_usecase: AsyncMock) -> None:
        """Test authentication failure when empty string token is provided."""
        # Execute and verify
        with pytest.raises(HTTPException) as exc_info:
            await get_current_auth_context(
                request=make_request(),
                token="",
                get_current_user_usecase=mock_usecase,
                settings=make_test_settings(),
            )

        # Verify - Empty string is falsy in Python
        assert exc_info.value.status_code == status.HTTP_401_UNAUTHORIZED
        assert exc_info.value.headers == {"WWW-Authenticate": "Bearer"}
        mock_usecase.execute.assert_not_called()

    @pytest.mark.asyncio
    async def test_get_current_user_invalid_token_format(self, mock_usecase: AsyncMock) -> None:
        """Test authentication failure with invalid token format."""
        # Setup
        invalid_token = "invalid_token"
        mock_usecase.execute.side_effect = AppException(AuthErrorCode.TOKEN_INVALID, "Invalid token format")

        # Execute and verify
        with pytest.raises(HTTPException) as exc_info:
            await get_current_auth_context(
                settings=make_test_settings(),
                request=make_request(),
                token=invalid_token,
                get_current_user_usecase=mock_usecase,
            )

        # Verify
        assert exc_info.value.status_code == status.HTTP_401_UNAUTHORIZED
        assert exc_info.value.headers == {"WWW-Authenticate": "Bearer"}

    @pytest.mark.asyncio
    async def test_get_current_user_expired_token(self, mock_usecase: AsyncMock) -> None:
        """Test authentication failure with expired token."""
        # Setup
        expired_token = "expired_session_token"
        mock_usecase.execute.side_effect = AppException(AuthErrorCode.TOKEN_EXPIRED, "Token has expired")

        # Execute and verify
        with pytest.raises(HTTPException) as exc_info:
            await get_current_auth_context(
                settings=make_test_settings(),
                request=make_request(),
                token=expired_token,
                get_current_user_usecase=mock_usecase,
            )

        # Verify
        assert exc_info.value.status_code == status.HTTP_401_UNAUTHORIZED
        assert exc_info.value.headers == {"WWW-Authenticate": "Bearer"}

    @pytest.mark.asyncio
    async def test_get_current_user_inactive_user(self, mock_usecase: AsyncMock) -> None:
        """Test authentication failure with inactive user."""
        # Setup
        token = "valid_token"
        mock_usecase.execute.side_effect = AppException(AuthErrorCode.USER_INACTIVE, "User account is inactive")

        # Execute and verify
        with pytest.raises(HTTPException) as exc_info:
            await get_current_auth_context(request=make_request(), token=token, get_current_user_usecase=mock_usecase)

        # Verify
        assert exc_info.value.status_code == status.HTTP_403_FORBIDDEN
        assert exc_info.value.headers == {"WWW-Authenticate": "Bearer"}

    @pytest.mark.asyncio
    async def test_get_current_user_disabled_api_key(self, mock_usecase: AsyncMock) -> None:
        """Test authentication failure with disabled API key."""
        # Setup
        api_key = "ak_disabled_key"
        mock_usecase.execute.side_effect = AppException(AuthErrorCode.API_KEY_INACTIVE, "API key has been disabled")

        # Execute and verify
        with pytest.raises(HTTPException) as exc_info:
            await get_current_auth_context(request=make_request(), token=api_key, get_current_user_usecase=mock_usecase)

        # Verify
        assert exc_info.value.status_code == status.HTTP_401_UNAUTHORIZED
        assert exc_info.value.headers == {"WWW-Authenticate": "Bearer"}

    @pytest.mark.asyncio
    async def test_get_current_user_expired_api_key(self, mock_usecase: AsyncMock) -> None:
        """Test authentication failure with expired API key."""
        # Setup
        api_key = "ak_expired_key"
        mock_usecase.execute.side_effect = AppException(AuthErrorCode.API_KEY_EXPIRED, "API key has expired")

        # Execute and verify
        with pytest.raises(HTTPException) as exc_info:
            await get_current_auth_context(request=make_request(), token=api_key, get_current_user_usecase=mock_usecase)

        # Verify
        assert exc_info.value.status_code == status.HTTP_401_UNAUTHORIZED
        assert exc_info.value.headers == {"WWW-Authenticate": "Bearer"}

    @pytest.mark.asyncio
    async def test_get_current_user_returns_admin_user(self, mock_usecase: AsyncMock) -> None:
        """Test successful authentication returning admin user."""
        # Setup
        admin_user = User(
            id=uuid.UUID("00000000-0000-0000-0000-000000000002"),
            username="admin",
            email="admin@example.com",
            role=UserRole.ADMIN,
            is_active=True,
        )
        token = "admin_token"
        mock_usecase.execute.return_value = GetCurrentUserUseCaseResponse(user=admin_user)

        # Execute
        context = await get_current_auth_context(
            settings=make_test_settings(),
            request=make_request(),
            token=token,
            get_current_user_usecase=mock_usecase,
        )
        result = await get_current_user(current_auth=context)

        # Verify
        assert result == admin_user
        assert result.role == UserRole.ADMIN

    @pytest.mark.asyncio
    async def test_get_current_user_www_authenticate_header_always_set(self, mock_usecase: AsyncMock) -> None:
        """Test that WWW-Authenticate header is always set on authentication errors."""
        # Setup - Test various error scenarios
        error_scenarios: list[tuple[str | None, Any]] = [
            (None, AuthErrorCode.TOKEN_MISSING),
            ("invalid", AppException(AuthErrorCode.TOKEN_INVALID)),
            ("expired", AppException(AuthErrorCode.TOKEN_EXPIRED)),
        ]

        for token, error in error_scenarios:
            if isinstance(error, AppException):
                mock_usecase.execute.side_effect = error

            # Execute and verify
            with pytest.raises(HTTPException) as exc_info:
                await get_current_auth_context(
                    settings=make_test_settings(),
                    request=make_request(),
                    token=token,
                    get_current_user_usecase=mock_usecase,
                )

            # Verify WWW-Authenticate header is present
            assert exc_info.value.headers is not None
            assert "WWW-Authenticate" in exc_info.value.headers
            assert exc_info.value.headers["WWW-Authenticate"] == "Bearer"

            # Reset mock for next iteration
            mock_usecase.reset_mock()

    @pytest.mark.asyncio
    async def test_get_current_user_usecase_exception_propagation(self, mock_usecase: AsyncMock) -> None:
        """Test that AppException from use case is properly converted to HTTPException."""
        # Setup
        token = "test_token"
        original_exception = AppException(AuthErrorCode.TOKEN_INVALID, "Custom error message")
        mock_usecase.execute.side_effect = original_exception

        # Execute and verify
        with pytest.raises(HTTPException) as exc_info:
            await get_current_auth_context(request=make_request(), token=token, get_current_user_usecase=mock_usecase)

        # Verify exception conversion
        assert exc_info.value.status_code == status.HTTP_401_UNAUTHORIZED
        assert exc_info.value.headers == {"WWW-Authenticate": "Bearer"}
        # Verify that the original exception is preserved in the chain
        assert exc_info.value.__cause__ == original_exception


def test_auth_database_dependency_closes_before_streaming_body() -> None:
    """Authentication resources must be released before a streaming response starts."""
    user = User(
        id=uuid.UUID("00000000-0000-0000-0000-000000000003"),
        username="stream-user",
        email="stream@example.com",
        role=UserRole.USER,
        is_active=True,
    )
    dependency_closed = False
    usecase = AsyncMock(spec=GetCurrentUserUseCase)
    usecase.execute.return_value = GetCurrentUserUseCaseResponse(user=user)

    async def get_scoped_usecase():
        nonlocal dependency_closed
        try:
            yield usecase
        finally:
            dependency_closed = True

    app = FastAPI()
    app.dependency_overrides[get_settings] = lambda: make_test_settings()
    app.dependency_overrides[get_get_current_user_usecase] = get_scoped_usecase

    async def stream(_user: User = Depends(get_current_user)) -> StreamingResponse:
        async def body():
            yield str(dependency_closed)

        return StreamingResponse(body(), media_type="text/plain")

    app.add_api_route("/stream", stream, methods=["GET"])
    client = make_http_test_client(app)
    response = client.get("/stream", headers={"Authorization": "Bearer test-token"})

    assert response.status_code == 200
    assert response.text == "True"
