"""CSRF token helpers and verification dependency."""

from __future__ import annotations

import secrets

from fastapi import Depends, Request, Response

from filomesa.domain.constants import SecretTokenSettings
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.system_config import CookieSameSite
from filomesa.infrastructure.config.settings import Settings
from filomesa.infrastructure.error_handlers import ErrorHandler
from filomesa.presentation.api.request_origin import is_trusted_origin_request
from filomesa.presentation.constants import AuthCookieName, AuthHeaderName, auth_cookie_name
from filomesa.presentation.dependencies.infrastructure_dependencies import get_settings

_UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def generate_csrf_token() -> str:
    """Generate a cryptographically secure CSRF token."""
    return secrets.token_urlsafe(SecretTokenSettings.CSRF_TOKEN_ENTROPY_BYTES)


def set_csrf_cookie(
    response: Response,
    token: str,
    *,
    secure: bool,
    same_site: CookieSameSite,
    max_age: int,
    domain: str | None = None,
) -> None:
    """Set the CSRF cookie on the response."""
    response.set_cookie(
        key=auth_cookie_name(AuthCookieName.CSRF_TOKEN, secure=secure),
        value=token,
        httponly=False,
        secure=secure,
        samesite=same_site.value,  # pyright: ignore[reportArgumentType]  # StrEnum value matches Literal
        path="/",
        domain=domain,
        max_age=max_age,
    )


async def issue_csrf_token(
    request: Request,
    response: Response,
    settings: Settings = Depends(get_settings),
) -> str:
    """Ensure a CSRF cookie and return the name the browser stores it under. Used by GET /auth/csrf.

    The frontend learns the cookie name from this call on every page load. An existing token is kept so that
    loading another page cannot rotate the token under a write that another tab is already sending.
    """
    cookie_name = auth_cookie_name(AuthCookieName.CSRF_TOKEN, secure=settings.auth.cookie_secure)
    token = request.cookies.get(cookie_name) or generate_csrf_token()
    set_csrf_cookie(
        response,
        token,
        secure=settings.auth.cookie_secure,
        same_site=settings.auth.cookie_same_site,
        domain=settings.auth.cookie_domain,
        max_age=settings.auth.refresh_token_expire_seconds,
    )
    return cookie_name


def _configured_origins(request: Request, settings: Settings) -> tuple[str, ...]:
    """CORS-trusted origins composed at startup, falling back to the configured list."""
    composed = getattr(request.app.state, "trusted_origins", None) if "app" in request.scope else None
    return tuple(composed) if composed is not None else tuple(settings.cors.origins)


async def verify_trusted_origin(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> None:
    """Reject an unsafe request whose Origin (or Referer fallback) is not a trusted origin."""
    if request.method not in _UNSAFE_METHODS:
        return
    if not is_trusted_origin_request(request, _configured_origins(request, settings)):
        error = AppException(AuthErrorCode.CSRF_TOKEN_INVALID)
        raise ErrorHandler.to_http_exception(error) from error


async def verify_csrf(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> None:
    """Verify origin and CSRF token for state-mutating requests that rely on the session Cookie.

    Skip conditions: safe method, no ``filomesa_session`` Cookie, or an ``Authorization`` header.
    A submitted Authorization header is the only credential considered (no cookie fallback), so the
    endpoint's auth dependency either validates it as an API key or rejects the request.
    Require condition: session Cookie, no Authorization header, unsafe method. The Origin check adds
    to, and never replaces, the double-submit token check.
    """
    if request.method not in _UNSAFE_METHODS:
        return

    if request.headers.get("authorization") is not None:
        return

    session_cookie = request.cookies.get(auth_cookie_name(AuthCookieName.SESSION, secure=settings.auth.cookie_secure))
    if not session_cookie:
        return

    await verify_trusted_origin(request, settings)

    cookie_value = request.cookies.get(auth_cookie_name(AuthCookieName.CSRF_TOKEN, secure=settings.auth.cookie_secure))
    if not cookie_value:
        error = AppException(AuthErrorCode.CSRF_TOKEN_MISSING)
        raise ErrorHandler.to_http_exception(error) from error

    header_value = request.headers.get(AuthHeaderName.CSRF_TOKEN)
    if not header_value:
        error = AppException(AuthErrorCode.CSRF_TOKEN_MISSING)
        raise ErrorHandler.to_http_exception(error) from error

    if not secrets.compare_digest(cookie_value, header_value):
        error = AppException(AuthErrorCode.CSRF_TOKEN_INVALID)
        raise ErrorHandler.to_http_exception(error) from error
