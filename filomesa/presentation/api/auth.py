from datetime import datetime
from enum import StrEnum

from fastapi import Depends, Request
from fastapi.security import OAuth2PasswordBearer
from pydantic import BaseModel

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.effective_user_role import effective_user_role
from filomesa.domain.value_objects.identifiers import AuthSessionId, RefreshSessionId
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.infrastructure.config.settings import Settings
from filomesa.infrastructure.error_handlers import ErrorHandler
from filomesa.presentation.constants import AuthCookieName, OAuthTokenURL, auth_cookie_name
from filomesa.presentation.dependencies.infrastructure_dependencies import get_settings
from filomesa.presentation.dependencies.usecase_dependencies import get_get_current_user_usecase
from filomesa.usecase.auth import AuthCredentialSource, GetCurrentUserUseCase, GetCurrentUserUseCaseRequest
from filomesa.usecase.auth.get_current_user import AuthMethod

# OAuth2 security scheme for tokens and API keys
oauth2_scheme = OAuth2PasswordBearer(tokenUrl=OAuthTokenURL.AUTH_LOGIN, auto_error=False)


class AuthTokenSource(StrEnum):
    """Source used to resolve the submitted authentication token."""

    HEADER = "header"
    COOKIE = "cookie"


class CurrentAuthContext(BaseModel):
    """Authenticated request context for presentation-layer auth decisions."""

    user: User
    auth_method: AuthMethod
    token_source: AuthTokenSource
    effective_role: UserRole
    api_key_scope: UserRole | None = None
    session_expires_at: datetime | None = None
    auth_session_id: AuthSessionId | None = None
    refresh_session_id: RefreshSessionId | None = None

    model_config = {"arbitrary_types_allowed": True}


def _to_bearer_http_exception(error: AppException) -> Exception:
    http_exception = ErrorHandler.to_http_exception(error)
    http_exception.headers = {"WWW-Authenticate": "Bearer"}
    return http_exception


async def get_current_user_auth_context(
    request: Request,
    token: str | None = Depends(oauth2_scheme),
    get_current_user_usecase: GetCurrentUserUseCase = Depends(get_get_current_user_usecase, scope="function"),
    settings: Settings = Depends(get_settings),
) -> CurrentAuthContext:
    """Get current authenticated context from Authorization header or session cookie."""
    return await _resolve_current_user_auth_context(
        request=request,
        settings=settings,
        token=token,
        get_current_user_usecase=get_current_user_usecase,
    )


async def _resolve_current_user_auth_context(
    *,
    request: Request,
    settings: Settings,
    token: str | None,
    get_current_user_usecase: GetCurrentUserUseCase,
) -> CurrentAuthContext:
    """Resolve and validate the submitted authentication credential."""
    token_source = AuthTokenSource.HEADER
    resolved_token = token
    if request.headers.get("authorization") is not None:
        # A submitted Authorization header is the only credential: malformed, empty, or non-Bearer
        # values fail instead of falling back to the session cookie.
        if not resolved_token:
            auth_error = AppException(AuthErrorCode.TOKEN_INVALID)
            raise _to_bearer_http_exception(auth_error) from auth_error
    elif not resolved_token:
        resolved_token = request.cookies.get(
            auth_cookie_name(AuthCookieName.SESSION, secure=settings.auth.cookie_secure)
        )
        token_source = AuthTokenSource.COOKIE

    if not resolved_token:
        auth_error = AppException(AuthErrorCode.TOKEN_MISSING)
        raise _to_bearer_http_exception(auth_error) from auth_error

    try:
        usecase_request = GetCurrentUserUseCaseRequest(
            token=resolved_token,
            credential_source=AuthCredentialSource(token_source.value),
        )
        response = await get_current_user_usecase.execute(usecase_request)
        return CurrentAuthContext(
            user=response.user,
            auth_method=response.auth_method,
            token_source=token_source,
            api_key_scope=response.api_key_scope,
            effective_role=effective_user_role(response.user.role, response.api_key_scope),
            session_expires_at=response.session_expires_at,
            auth_session_id=response.auth_session_id,
            refresh_session_id=response.refresh_session_id,
        )
    except AppException as e:
        raise _to_bearer_http_exception(e) from e


get_current_auth_context = get_current_user_auth_context


async def get_current_browser_session_auth_context(
    request: Request,
    token: str | None = Depends(oauth2_scheme),
    get_current_user_usecase: GetCurrentUserUseCase = Depends(get_get_current_user_usecase, scope="function"),
    settings: Settings = Depends(get_settings),
) -> CurrentAuthContext:
    """Require a cookie-authenticated browser session with a persisted identity."""
    if token is not None or request.headers.get("authorization") is not None:
        auth_error = AppException(AuthErrorCode.TOKEN_INVALID)
        raise _to_bearer_http_exception(auth_error) from auth_error

    current_auth = await _resolve_current_user_auth_context(
        request=request,
        settings=settings,
        token=None,
        get_current_user_usecase=get_current_user_usecase,
    )
    if (
        current_auth.token_source != AuthTokenSource.COOKIE
        or current_auth.auth_method != AuthMethod.SESSION
        or current_auth.auth_session_id is None
    ):
        auth_error = AppException(AuthErrorCode.TOKEN_INVALID)
        raise _to_bearer_http_exception(auth_error) from auth_error
    return current_auth


async def get_current_user(current_auth: CurrentAuthContext = Depends(get_current_user_auth_context)) -> User:
    """Get current authenticated user from a session token or API key.

    Token validation and AppException-to-HTTPException conversion happen in the context dependency.
    """
    return current_auth.user
