"""Tests for infrastructure.middleware.security_headers module."""

from unittest.mock import AsyncMock, Mock

import pytest
from starlette.requests import Request
from starlette.responses import Response

from filomesa.infrastructure.config.settings import SecurityHeaderSettings
from filomesa.infrastructure.middleware.security_headers import (
    DEV_CSP_POLICY,
    SecurityHeadersMiddleware,
    build_content_security_policy,
)


def _security_settings(
    *,
    content_security_policy: str = "frame-ancestors 'none'",
    allow_insecure_media_http: bool = False,
    media_delivery_origin: str | None = None,
    hsts_enabled: bool = False,
) -> SecurityHeaderSettings:
    return SecurityHeaderSettings(
        x_content_type_options="nosniff",
        referrer_policy="strict-origin-when-cross-origin",
        content_security_policy=content_security_policy,
        allow_insecure_media_http=allow_insecure_media_http,
        media_delivery_origin=media_delivery_origin,
        hsts_enabled=hsts_enabled,
    )


class TestSecurityHeadersMiddleware:
    """Test SecurityHeadersMiddleware."""

    @pytest.mark.asyncio
    async def test_default_response_header_allows_injected_style_elements_only(self):
        security_settings = _security_settings(
            content_security_policy=(
                "frame-ancestors 'none'; default-src 'self'; script-src 'self'; "
                "style-src 'self'; style-src-elem 'self' 'unsafe-inline'; "
                "style-src-attr 'unsafe-inline'; img-src 'self' data: blob:; "
                "font-src 'self' data:; base-uri 'self'; form-action 'self'; object-src 'none'"
            )
        )
        middleware = SecurityHeadersMiddleware(Mock(), security_settings)
        result = await middleware.dispatch(Mock(spec=Request), AsyncMock(return_value=Response(content="test")))

        assert result.headers["Content-Security-Policy"] == (
            "frame-ancestors 'none'; default-src 'self'; script-src 'self'; "
            "style-src 'self'; style-src-elem 'self' 'unsafe-inline'; "
            "style-src-attr 'unsafe-inline'; img-src 'self' data: blob:; "
            "font-src 'self' data:; base-uri 'self'; form-action 'self'; object-src 'none'"
        )

    @pytest.mark.asyncio
    async def test_adds_security_headers_to_response(self):
        """Should add security headers to response."""
        security_settings = _security_settings()

        app = Mock()
        middleware = SecurityHeadersMiddleware(app, security_settings)

        request = Mock(spec=Request)
        response = Response(content="test")
        call_next = AsyncMock(return_value=response)

        result = await middleware.dispatch(request, call_next)

        assert result.headers["X-Content-Type-Options"] == "nosniff"
        assert result.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
        assert result.headers["Content-Security-Policy"] == "frame-ancestors 'none'; img-src 'self' data: blob:"

    @pytest.mark.asyncio
    async def test_adds_browser_hardening_headers_and_hsts_only_when_enabled(self):
        """Permissions-Policy and COOP are always set; HSTS only when the operator enabled it."""
        app = Mock()
        secure = SecurityHeadersMiddleware(app, _security_settings(hsts_enabled=True))
        insecure = SecurityHeadersMiddleware(app, _security_settings())

        secure_result = await secure.dispatch(Mock(spec=Request), AsyncMock(return_value=Response(content="x")))
        insecure_result = await insecure.dispatch(Mock(spec=Request), AsyncMock(return_value=Response(content="x")))

        assert secure_result.headers["Strict-Transport-Security"] == "max-age=31536000"
        assert "Strict-Transport-Security" not in insecure_result.headers
        for result in (secure_result, insecure_result):
            assert result.headers["Permissions-Policy"] == (
                "accelerometer=(), autoplay=(), camera=(), geolocation=(), gyroscope=(), magnetometer=(), "
                "microphone=(), payment=(), usb=()"
            )
            assert result.headers["Cross-Origin-Opener-Policy"] == "same-origin"

    @pytest.mark.asyncio
    async def test_uses_dev_csp_when_docs_enabled(self):
        """Should use development CSP when enable_docs is True."""
        security_settings = _security_settings(
            content_security_policy="frame-ancestors 'none'",
            allow_insecure_media_http=False,
        )

        app = Mock()
        middleware = SecurityHeadersMiddleware(app, security_settings, enable_docs=True)

        request = Mock(spec=Request)
        response = Response(content="test")
        call_next = AsyncMock(return_value=response)

        result = await middleware.dispatch(request, call_next)

        assert result.headers["Content-Security-Policy"] == DEV_CSP_POLICY
        assert result.headers["Content-Security-Policy"] != security_settings.content_security_policy

    @pytest.mark.asyncio
    async def test_uses_dev_csp_with_http_media_when_enabled(self):
        """Docs CSP should add only the configured HTTP delivery origin when the opt-in is enabled."""
        security_settings = _security_settings(
            content_security_policy="frame-ancestors 'none'",
            allow_insecure_media_http=True,
            media_delivery_origin="http://seaweedfs:8333",
        )

        app = Mock()
        middleware = SecurityHeadersMiddleware(app, security_settings, enable_docs=True)

        request = Mock(spec=Request)
        response = Response(content="test")
        call_next = AsyncMock(return_value=response)

        result = await middleware.dispatch(request, call_next)

        assert "img-src 'self' data: blob: http://seaweedfs:8333" in result.headers["Content-Security-Policy"]
        assert "http: " not in result.headers["Content-Security-Policy"].replace("http://", "")

    @pytest.mark.asyncio
    async def test_uses_production_csp_when_docs_disabled(self):
        """Should use production CSP when enable_docs is False."""
        security_settings = _security_settings(
            content_security_policy="frame-ancestors 'none'; default-src 'self'",
        )

        app = Mock()
        middleware = SecurityHeadersMiddleware(app, security_settings, enable_docs=False)

        request = Mock(spec=Request)
        response = Response(content="test")
        call_next = AsyncMock(return_value=response)

        result = await middleware.dispatch(request, call_next)

        assert (
            result.headers["Content-Security-Policy"]
            == "frame-ancestors 'none'; default-src 'self'; img-src 'self' data: blob:"
        )
        assert result.headers["Content-Security-Policy"] != DEV_CSP_POLICY

    @pytest.mark.asyncio
    async def test_preserves_existing_response_content(self):
        """Should preserve the original response content and status."""
        security_settings = _security_settings()
        app = Mock()
        middleware = SecurityHeadersMiddleware(app, security_settings)

        request = Mock(spec=Request)
        original_response = Response(content="original content", status_code=201)
        call_next = AsyncMock(return_value=original_response)

        result = await middleware.dispatch(request, call_next)

        assert result.status_code == 201
        assert result.body == b"original content"

    def test_dev_csp_policy_constant(self):
        """Should define DEV_CSP_POLICY with relaxed rules."""
        assert "unsafe-inline" in DEV_CSP_POLICY
        assert "unsafe-eval" in DEV_CSP_POLICY
        assert "frame-ancestors 'none'" in DEV_CSP_POLICY
        assert "img-src 'self' data: blob:" in DEV_CSP_POLICY
        assert "img-src 'self' data: https:" not in DEV_CSP_POLICY

    def test_build_content_security_policy_adds_https_delivery_origin(self):
        """An explicit HTTPS delivery origin is the only remote image source added."""
        policy = "default-src 'self'; img-src 'self' data: blob:"

        result = build_content_security_policy(
            policy, media_delivery_origin="https://media.example", allow_insecure_media_http=False
        )

        assert result == "default-src 'self'; img-src 'self' data: blob: https://media.example"

    def test_build_content_security_policy_omits_http_delivery_origin_without_opt_in(self):
        """HTTP delivery origins require the explicit insecure media opt-in."""
        policy = "default-src 'self'; img-src 'self' data: blob:"

        result = build_content_security_policy(
            policy, media_delivery_origin="http://seaweedfs:8333", allow_insecure_media_http=False
        )

        assert result == policy

    def test_build_content_security_policy_allows_http_delivery_origin_with_opt_in(self):
        """The insecure opt-in permits only the configured HTTP delivery origin, never http: broadly."""
        policy = "default-src 'self'; img-src 'self' data: blob:"

        result = build_content_security_policy(
            policy, media_delivery_origin="http://seaweedfs:8333", allow_insecure_media_http=True
        )

        assert result == "default-src 'self'; img-src 'self' data: blob: http://seaweedfs:8333"
        assert " http: " not in f" {result} "

    def test_build_content_security_policy_keeps_operator_owned_img_src(self):
        """Stored custom image sources are operator-owned and are not rewritten."""
        policy = "default-src 'self'; img-src 'self' https://cdn.example"

        result = build_content_security_policy(policy, media_delivery_origin=None, allow_insecure_media_http=True)

        assert result == policy

    def test_build_content_security_policy_does_not_duplicate_delivery_origin(self):
        """A delivery origin already present in the stored policy is not repeated."""
        policy = "img-src 'self' https://media.example"

        result = build_content_security_policy(
            policy, media_delivery_origin="https://media.example", allow_insecure_media_http=False
        )

        assert result == policy

    def test_build_content_security_policy_fallback_img_src_is_narrow(self):
        """A stored policy without img-src gets the narrow fallback, without broad https:/http:."""
        result = build_content_security_policy(
            "default-src 'self'", media_delivery_origin=None, allow_insecure_media_http=True
        )

        assert result == "default-src 'self'; img-src 'self' data: blob:"
