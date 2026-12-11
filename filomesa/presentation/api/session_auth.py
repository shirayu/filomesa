from fastapi import APIRouter, Depends, Request, Response
from fastapi.security import OAuth2PasswordRequestForm

from filomesa.domain.auth.models import UserInfo
from filomesa.domain.constants import SecretTokenSettings
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.config.settings import Settings
from filomesa.infrastructure.error_handlers import ErrorHandler
from filomesa.presentation.api import handle_app_exceptions
from filomesa.presentation.api.auth import (
    CurrentAuthContext,
    get_current_browser_session_auth_context,
)
from filomesa.presentation.api.csrf import issue_csrf_token, set_csrf_cookie, verify_trusted_origin
from filomesa.presentation.constants import APIPrefix, APIRoute, APITag, AuthCookieName, auth_cookie_name
from filomesa.presentation.dependencies.infrastructure_dependencies import get_settings
from filomesa.presentation.dependencies.usecase_dependencies import (
    get_authenticate_user_usecase,
    get_logout_usecase,
    get_refresh_token_usecase,
)
from filomesa.presentation.schemas.error import LOGIN_ENDPOINT_RESPONSES, STANDARD_ERROR_RESPONSES
from filomesa.presentation.schemas.responses.auth import (
    CsrfCookieResponse,
    LoginResponse,
    LogoutResponse,
    RefreshTokenResponse,
)
from filomesa.usecase.auth import (
    AuthenticateUserUseCase,
    AuthenticateUserUseCaseRequest,
    LogoutUseCase,
    LogoutUseCaseRequest,
    RefreshTokenUseCase,
    RefreshTokenUseCaseRequest,
)

router = APIRouter(prefix=APIPrefix.AUTH, tags=[APITag.AUTHENTICATION])

_REFRESH_COOKIE_PATH = APIPrefix.AUTH + APIRoute.AUTH_REFRESH


def _set_session_cookie(response: Response, token: str, *, settings: Settings) -> None:
    response.set_cookie(
        key=auth_cookie_name(AuthCookieName.SESSION, secure=settings.auth.cookie_secure),
        value=token,
        httponly=True,
        secure=settings.auth.cookie_secure,
        samesite=settings.auth.cookie_same_site.value,  # pyright: ignore[reportArgumentType]  # StrEnum values match Starlette's SameSite literals.
        path="/",
        domain=settings.auth.cookie_domain,
        max_age=settings.auth.access_session_expire_seconds,
    )


def _set_refresh_cookie(response: Response, token: str, *, settings: Settings) -> None:
    response.set_cookie(
        key=auth_cookie_name(AuthCookieName.REFRESH_TOKEN, secure=settings.auth.cookie_secure),
        value=token,
        httponly=True,
        secure=settings.auth.cookie_secure,
        samesite=settings.auth.cookie_same_site.value,  # pyright: ignore[reportArgumentType]  # StrEnum values match Starlette's SameSite literals.
        path=_REFRESH_COOKIE_PATH,
        domain=settings.auth.cookie_domain,
        max_age=settings.auth.refresh_token_expire_seconds,
    )


def delete_auth_cookies(response: Response, *, settings: Settings) -> None:
    """Delete the active session, refresh, and CSRF cookies."""
    _samesite = settings.auth.cookie_same_site.value  # pyright: ignore[reportArgumentType]  # StrEnum values match Starlette's SameSite literals.
    _secure = settings.auth.cookie_secure
    _domain = settings.auth.cookie_domain
    response.delete_cookie(
        key=auth_cookie_name(AuthCookieName.SESSION, secure=_secure),
        path="/",
        domain=_domain,
        secure=_secure,
        samesite=_samesite,  # pyright: ignore[reportArgumentType]  # Shared cookie helper keeps issuance and deletion attributes aligned.
        httponly=True,
    )
    response.delete_cookie(
        key=auth_cookie_name(AuthCookieName.REFRESH_TOKEN, secure=_secure),
        path=_REFRESH_COOKIE_PATH,
        domain=_domain,
        secure=_secure,
        samesite=_samesite,  # pyright: ignore[reportArgumentType]  # Shared cookie helper keeps issuance and deletion attributes aligned.
        httponly=True,
    )
    response.delete_cookie(
        key=auth_cookie_name(AuthCookieName.CSRF_TOKEN, secure=_secure),
        path="/",
        domain=_domain,
        secure=_secure,
        samesite=_samesite,  # pyright: ignore[reportArgumentType]  # Shared cookie helper keeps issuance and deletion attributes aligned.
        httponly=False,
    )


@router.get(APIRoute.AUTH_CSRF, response_model=CsrfCookieResponse)
async def get_csrf_token(
    response: Response,
    cookie_name: str = Depends(issue_csrf_token),
) -> CsrfCookieResponse:
    """Issue a CSRF cookie and report its name, which depends on the `Secure` setting. No authentication required."""
    return CsrfCookieResponse(cookie_name=cookie_name)


@router.post(
    APIRoute.AUTH_LOGIN,
    response_model=LoginResponse,
    responses=LOGIN_ENDPOINT_RESPONSES,
    dependencies=[Depends(verify_trusted_origin)],
)
@handle_app_exceptions
async def login(
    response: Response,
    request: Request,
    form_data: OAuth2PasswordRequestForm = Depends(),
    authenticate_user_usecase: AuthenticateUserUseCase = Depends(get_authenticate_user_usecase),
    settings: Settings = Depends(get_settings),
) -> LoginResponse:
    """Authenticate user and set auth cookies."""
    usecase_request = AuthenticateUserUseCaseRequest(
        username=form_data.username,
        password=form_data.password,
        user_agent=request.headers.get("user-agent"),
    )
    uc_response = await authenticate_user_usecase.execute(usecase_request)
    user_info = UserInfo(
        id=uc_response.user.id,
        username=uc_response.user.username,
        email=uc_response.user.email,
        role=uc_response.user.role,
        is_active=uc_response.user.is_active,
    )

    _set_session_cookie(response, uc_response.plain_session_token, settings=settings)
    _set_refresh_cookie(response, uc_response.plain_refresh_token, settings=settings)
    set_csrf_cookie(
        response,
        _new_csrf_token(),
        secure=settings.auth.cookie_secure,
        same_site=settings.auth.cookie_same_site,
        domain=settings.auth.cookie_domain,
        max_age=settings.auth.refresh_token_expire_seconds,
    )

    return LoginResponse(
        user=user_info,
        session_expires_at=uc_response.session_expires_at,
    )


@router.post(
    APIRoute.AUTH_LOGOUT,
    response_model=LogoutResponse,
    responses=STANDARD_ERROR_RESPONSES,
)
@handle_app_exceptions
async def logout(
    response: Response,
    current_auth: CurrentAuthContext = Depends(get_current_browser_session_auth_context),
    logout_usecase: LogoutUseCase = Depends(get_logout_usecase),
    settings: Settings = Depends(get_settings),
) -> LogoutResponse:
    """Logout user, invalidate tokens, and delete auth cookies."""
    user_id = current_auth.user.id
    assert user_id is not None
    assert current_auth.auth_session_id is not None
    result = await logout_usecase.execute(
        LogoutUseCaseRequest(
            user_id=user_id,
            auth_session_id=current_auth.auth_session_id,
            refresh_session_id=current_auth.refresh_session_id,
        )
    )
    delete_auth_cookies(response, settings=settings)
    return LogoutResponse(
        message="Successfully logged out",
        remaining_active_session_count=result.remaining_active_session_count,
    )


@router.post(
    APIRoute.AUTH_REFRESH,
    response_model=RefreshTokenResponse,
    responses=STANDARD_ERROR_RESPONSES,
    dependencies=[Depends(verify_trusted_origin)],
)
@handle_app_exceptions
async def refresh_token(
    request: Request,
    response: Response,
    refresh_token_usecase: RefreshTokenUseCase = Depends(get_refresh_token_usecase),
    settings: Settings = Depends(get_settings),
) -> RefreshTokenResponse:
    """Rotate refresh session and issue a new session cookie."""
    if request.headers.get("authorization") is not None:
        error = AppException(AuthErrorCode.TOKEN_INVALID)
        raise ErrorHandler.to_http_exception(error) from error

    plain_refresh = request.cookies.get(
        auth_cookie_name(AuthCookieName.REFRESH_TOKEN, secure=settings.auth.cookie_secure)
    )
    if not plain_refresh:
        error = AppException(AuthErrorCode.TOKEN_MISSING)
        raise ErrorHandler.to_http_exception(error) from error

    uc_request = RefreshTokenUseCaseRequest(
        plain_refresh_token=plain_refresh,
    )
    uc_response = await refresh_token_usecase.execute(uc_request)

    _set_session_cookie(response, uc_response.plain_session_token, settings=settings)
    _set_refresh_cookie(response, uc_response.plain_refresh_token, settings=settings)

    return RefreshTokenResponse(
        session_expires_at=uc_response.session_expires_at,
    )


def _new_csrf_token() -> str:
    import secrets

    return secrets.token_urlsafe(SecretTokenSettings.SESSION_TOKEN_ENTROPY_BYTES)
