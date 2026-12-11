"""Tests for CSRF token helpers and verification dependency."""

from __future__ import annotations

import secrets

import pytest
from fastapi import HTTPException, Response, status
from starlette.requests import Request

from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.infrastructure.config.settings import Settings
from filomesa.presentation.api.csrf import generate_csrf_token, issue_csrf_token, verify_csrf, verify_trusted_origin
from tests.auth_cookie_names import INSECURE_CSRF_COOKIE as CSRF_COOKIE
from tests.auth_cookie_names import INSECURE_SESSION_COOKIE as SESSION_COOKIE
from tests.settings_factory import make_test_settings


def _make_settings(*, cookie_secure: bool = False) -> Settings:
    """Build minimal settings with cookie_secure override."""
    settings = make_test_settings(host="127.0.0.1", port=8000)
    return settings.model_copy(update={"auth": settings.auth.model_copy(update={"cookie_secure": cookie_secure})})


def _make_request(
    method: str = "GET",
    cookies: dict[str, str] | None = None,
    headers: dict[str, str] | None = None,
    origin: str | None = "http://app.example",
) -> Request:
    """Build a minimal Starlette Request for unit tests (same-origin by default)."""
    cookie_header = "; ".join(f"{k}={v}" for k, v in (cookies or {}).items()).encode()
    raw_headers: list[tuple[bytes, bytes]] = [(b"host", b"app.example")]
    if origin is not None:
        raw_headers.append((b"origin", origin.encode()))
    if cookie_header:
        raw_headers.append((b"cookie", cookie_header))
    for name, value in (headers or {}).items():
        raw_headers.append((name.lower().encode(), value.encode()))
    return Request(
        {
            "type": "http",
            "method": method.upper(),
            "path": "/api/something",
            "headers": raw_headers,
        }
    )


class TestGenerateCsrfToken:
    def test_returns_string(self) -> None:
        token = generate_csrf_token()
        assert isinstance(token, str)

    def test_sufficient_entropy(self) -> None:
        token = generate_csrf_token()
        # token_urlsafe(32) yields at least 43 base64url chars
        assert len(token) >= 40

    def test_tokens_are_unique(self) -> None:
        tokens = {generate_csrf_token() for _ in range(20)}
        assert len(tokens) == 20


class TestVerifyCsrfSecureCookieNames:
    @pytest.mark.asyncio
    async def test_secure_deployment_reads_only_the_prefixed_cookies(self) -> None:
        """A leftover unprefixed cookie must not satisfy or trigger CSRF checks for a `Secure` deployment."""
        settings = _make_settings(cookie_secure=True)
        unprefixed_only = _make_request(method="POST", cookies={SESSION_COOKIE: "session", CSRF_COOKIE: "token"})
        await verify_csrf(request=unprefixed_only, settings=settings)  # no recognized session cookie: skipped

        prefixed = _make_request(
            method="POST",
            cookies={"__Secure-filomesa_session": "session", "__Secure-filomesa_csrf_token": "token"},
            headers={"x-csrf-token": "token"},
        )
        await verify_csrf(request=prefixed, settings=settings)  # must not raise


class TestVerifyCsrf:
    @pytest.mark.asyncio
    async def test_get_request_is_skipped(self) -> None:
        """Safe methods are always allowed regardless of cookies."""
        request = _make_request(
            method="GET",
            cookies={SESSION_COOKIE: "some_token", CSRF_COOKIE: "abc"},
        )
        settings = _make_settings()
        await verify_csrf(request=request, settings=settings)  # must not raise

    @pytest.mark.asyncio
    async def test_post_without_session_cookie_is_skipped(self) -> None:
        """Pure Bearer / API-key requests (no access-token Cookie) skip CSRF."""
        request = _make_request(method="POST")
        settings = _make_settings()
        await verify_csrf(request=request, settings=settings)  # must not raise

    @pytest.mark.asyncio
    async def test_post_with_session_cookie_and_valid_header_passes(self) -> None:
        token = secrets.token_urlsafe(32)
        request = _make_request(
            method="POST",
            cookies={
                SESSION_COOKIE: "session_token",
                CSRF_COOKIE: token,
            },
            headers={"X-CSRF-Token": token},
        )
        settings = _make_settings()
        await verify_csrf(request=request, settings=settings)  # must not raise

    @pytest.mark.asyncio
    async def test_post_with_session_cookie_but_no_csrf_cookie_raises_missing(self) -> None:
        request = _make_request(
            method="POST",
            cookies={SESSION_COOKIE: "session_token"},
            headers={"X-CSRF-Token": "some_value"},
        )
        settings = _make_settings()

        with pytest.raises(HTTPException) as exc_info:
            await verify_csrf(request=request, settings=settings)

        assert exc_info.value.status_code == status.HTTP_403_FORBIDDEN

    @pytest.mark.asyncio
    async def test_post_with_session_cookie_but_no_csrf_header_raises_missing(self) -> None:
        token = secrets.token_urlsafe(32)
        request = _make_request(
            method="POST",
            cookies={
                SESSION_COOKIE: "session_token",
                CSRF_COOKIE: token,
            },
        )
        settings = _make_settings()

        with pytest.raises(HTTPException) as exc_info:
            await verify_csrf(request=request, settings=settings)

        assert exc_info.value.status_code == status.HTTP_403_FORBIDDEN

    @pytest.mark.asyncio
    async def test_pending_cleanup_post_with_cookie_auth_requires_csrf_header(self) -> None:
        token = secrets.token_urlsafe(32)
        request = _make_request(
            method="POST",
            cookies={
                SESSION_COOKIE: "session_token",
                CSRF_COOKIE: token,
            },
        )
        request.scope["path"] = "/api/media/pending/delete"
        settings = _make_settings()

        with pytest.raises(HTTPException) as exc_info:
            await verify_csrf(request=request, settings=settings)

        assert exc_info.value.status_code == status.HTTP_403_FORBIDDEN

    @pytest.mark.asyncio
    async def test_post_with_mismatched_csrf_raises_invalid(self) -> None:
        request = _make_request(
            method="POST",
            cookies={
                SESSION_COOKIE: "session_token",
                CSRF_COOKIE: "cookie_value",
            },
            headers={"X-CSRF-Token": "different_value"},
        )
        settings = _make_settings()

        with pytest.raises(HTTPException) as exc_info:
            await verify_csrf(request=request, settings=settings)

        assert exc_info.value.status_code == status.HTTP_403_FORBIDDEN

    @pytest.mark.asyncio
    @pytest.mark.parametrize("method", ["PUT", "PATCH", "DELETE"])
    async def test_all_unsafe_methods_require_csrf_when_cookie_present(self, method: str) -> None:
        request = _make_request(
            method=method,
            cookies={SESSION_COOKIE: "session_token"},
        )
        settings = _make_settings()

        with pytest.raises(HTTPException) as exc_info:
            await verify_csrf(request=request, settings=settings)

        assert exc_info.value.status_code == status.HTTP_403_FORBIDDEN

    @pytest.mark.asyncio
    async def test_authorization_header_takes_precedence_over_session_cookie(self) -> None:
        """A submitted Authorization header disables the cookie path; the auth dependency judges it."""
        request = _make_request(
            method="POST",
            cookies={SESSION_COOKIE: "session_token"},
            headers={"Authorization": "Bearer some_header_token"},
            origin=None,
        )
        await verify_csrf(request=request, settings=_make_settings())  # must not raise

    @pytest.mark.asyncio
    @pytest.mark.parametrize("origin", [None, "http://evil.example", "null", ""])
    async def test_cookie_mutation_requires_trusted_origin_before_token_check(self, origin: str | None) -> None:
        token = secrets.token_urlsafe(32)
        request = _make_request(
            method="POST",
            cookies={SESSION_COOKIE: "session_token", CSRF_COOKIE: token},
            headers={"X-CSRF-Token": token},
            origin=origin,
        )

        with pytest.raises(HTTPException) as exc_info:
            await verify_csrf(request=request, settings=_make_settings())

        assert exc_info.value.status_code == status.HTTP_403_FORBIDDEN
        assert AuthErrorCode.CSRF_TOKEN_INVALID in str(exc_info.value.detail)

    @pytest.mark.asyncio
    async def test_trusted_origin_does_not_replace_double_submit(self) -> None:
        request = _make_request(method="POST", cookies={SESSION_COOKIE: "session_token"})

        with pytest.raises(HTTPException) as exc_info:
            await verify_csrf(request=request, settings=_make_settings())

        assert AuthErrorCode.CSRF_TOKEN_MISSING in str(exc_info.value.detail)

    @pytest.mark.asyncio
    async def test_csrf_error_code_is_missing_when_both_absent(self) -> None:
        """When both CSRF cookie and header are missing, error code is csrfTokenMissing."""
        request = _make_request(
            method="POST",
            cookies={SESSION_COOKIE: "session_token"},
        )
        settings = _make_settings()

        with pytest.raises(HTTPException) as exc_info:
            await verify_csrf(request=request, settings=settings)

        detail = exc_info.value.detail
        assert AuthErrorCode.CSRF_TOKEN_MISSING in str(detail)

    @pytest.mark.asyncio
    async def test_csrf_error_code_is_invalid_when_values_differ(self) -> None:
        """When CSRF values don't match, error code is csrfTokenInvalid."""
        request = _make_request(
            method="POST",
            cookies={
                SESSION_COOKIE: "session_token",
                CSRF_COOKIE: "abc",
            },
            headers={"X-CSRF-Token": "xyz"},
        )
        settings = _make_settings()

        with pytest.raises(HTTPException) as exc_info:
            await verify_csrf(request=request, settings=settings)

        detail = exc_info.value.detail
        assert AuthErrorCode.CSRF_TOKEN_INVALID in str(detail)


class TestSetCsrfCookieMaxAge:
    @pytest.mark.asyncio
    async def test_issue_csrf_token_sets_max_age(self) -> None:
        """CSRF cookie issued by GET /auth/csrf must be persistent (max_age set)."""
        from starlette.responses import Response

        from filomesa.presentation.api.csrf import issue_csrf_token

        settings = _make_settings()
        response = Response()
        await issue_csrf_token(request=_make_request(), response=response, settings=settings)
        set_cookie = response.headers.get("set-cookie", "").lower()
        assert "max-age=" in set_cookie

    @pytest.mark.asyncio
    async def test_issue_csrf_token_max_age_matches_refresh_token_expire(self) -> None:
        """CSRF cookie max_age must equal refresh_token_expire_seconds."""
        from starlette.responses import Response

        from filomesa.presentation.api.csrf import issue_csrf_token

        settings = _make_settings()
        response = Response()
        await issue_csrf_token(request=_make_request(), response=response, settings=settings)
        set_cookie = response.headers.get("set-cookie", "").lower()
        expected = f"max-age={settings.auth.refresh_token_expire_seconds}"
        assert expected in set_cookie


class TestVerifyTrustedOrigin:
    @pytest.mark.asyncio
    async def test_safe_method_is_skipped_without_origin_headers(self) -> None:
        request = _make_request(method="GET")
        await verify_trusted_origin(request=request, settings=_make_settings())  # must not raise


class TestIssueCsrfToken:
    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("cookie_secure", "expected_name"),
        [(True, "__Secure-filomesa_csrf_token"), (False, "filomesa_csrf_token")],
    )
    async def test_issue_csrf_token_reports_the_name_the_cookie_is_stored_under(
        self, cookie_secure: bool, expected_name: str
    ) -> None:
        """The frontend cannot derive the name, so the issuing call returns it."""
        from filomesa.presentation.api.csrf import issue_csrf_token

        response = Response()
        name = await issue_csrf_token(
            request=_make_request(), response=response, settings=_make_settings(cookie_secure=cookie_secure)
        )

        assert name == expected_name
        assert response.headers.get("set-cookie", "").startswith(f"{expected_name}=")

    @pytest.mark.asyncio
    async def test_existing_token_is_kept_so_another_page_load_cannot_rotate_it(self) -> None:
        request = _make_request(cookies={"filomesa_csrf_token": "existing-token"})
        response = Response()

        await issue_csrf_token(request=request, response=response, settings=_make_settings())

        assert response.headers.get("set-cookie", "").startswith("filomesa_csrf_token=existing-token;")

    @pytest.mark.asyncio
    async def test_token_for_the_other_cookie_name_is_not_reused(self) -> None:
        """An unprefixed leftover must not become the token of a `Secure` deployment."""
        request = _make_request(cookies={"filomesa_csrf_token": "leftover"})
        response = Response()

        await issue_csrf_token(request=request, response=response, settings=_make_settings(cookie_secure=True))

        assert "leftover" not in response.headers.get("set-cookie", "")
