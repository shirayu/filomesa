"""Security headers middleware."""

from collections.abc import Awaitable, Callable

from starlette.datastructures import MutableHeaders
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response
from starlette.types import ASGIApp

from filomesa.infrastructure.config.settings import SecurityHeaderSettings

# Development CSP policy for when docs are enabled
DEV_CSP_POLICY = (
    "frame-ancestors 'none'; "
    "default-src 'self' 'unsafe-inline' 'unsafe-eval'; "
    "style-src 'self' 'unsafe-inline' https:; "
    "script-src 'self' 'unsafe-inline' 'unsafe-eval' https:; "
    "img-src 'self' data: blob:; "
    "font-src 'self' https: data:; "
    "connect-src 'self' https: wss:"
)


def build_content_security_policy(
    policy: str, *, media_delivery_origin: str | None, allow_insecure_media_http: bool
) -> str:
    """Resolve the runtime image sources without rewriting operator-owned stored policy.

    A stored img-src directive is kept as is. The configured media delivery origin is the only remote image
    source added; an http: origin additionally requires the explicit insecure media opt-in.
    """
    directives = [directive.strip() for directive in policy.split(";") if directive.strip()]
    img_src_index = next(
        (index for index, directive in enumerate(directives) if directive.split()[0] == "img-src"), None
    )
    sources = ["'self'", "data:", "blob:"] if img_src_index is None else directives[img_src_index].split()[1:]

    if media_delivery_origin is not None and media_delivery_origin not in sources:
        if media_delivery_origin.startswith("https://") or allow_insecure_media_http:
            sources.append(media_delivery_origin)

    if img_src_index is None:
        directives.append(f"img-src {' '.join(sources)}")
    else:
        directives[img_src_index] = f"img-src {' '.join(sources)}"
    return "; ".join(directives)


# Fixed browser-hardening values: not stored in system config. Only whether HSTS is sent is operator-controlled
# (environment setting), because browsers remember it per host name and it can lock out other http services.
# HSTS deliberately omits includeSubDomains and preload because subdomain HTTPS coverage is deployment-specific.
HSTS_VALUE = "max-age=31536000"
# The frontend uses no camera, microphone, geolocation, or payment API, so every one is disabled.
PERMISSIONS_POLICY = (
    "accelerometer=(), autoplay=(), camera=(), geolocation=(), gyroscope=(), magnetometer=(), "
    "microphone=(), payment=(), usb=()"
)
# COEP is intentionally not set: it would break cross-origin presigned media loads.
CROSS_ORIGIN_OPENER_POLICY = "same-origin"


def apply_security_headers(
    headers: MutableHeaders,
    security_settings: SecurityHeaderSettings,
    *,
    enable_docs: bool,
) -> None:
    """Set the security headers shared by API responses and static file responses."""
    headers["X-Content-Type-Options"] = security_settings.x_content_type_options
    headers["Referrer-Policy"] = security_settings.referrer_policy
    headers["Permissions-Policy"] = PERMISSIONS_POLICY
    headers["Cross-Origin-Opener-Policy"] = CROSS_ORIGIN_OPENER_POLICY
    if security_settings.hsts_enabled:
        headers["Strict-Transport-Security"] = HSTS_VALUE

    # Use relaxed CSP for development when enable_docs is True
    headers["Content-Security-Policy"] = build_content_security_policy(
        DEV_CSP_POLICY if enable_docs else security_settings.content_security_policy,
        media_delivery_origin=security_settings.media_delivery_origin,
        allow_insecure_media_http=bool(security_settings.allow_insecure_media_http),
    )


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Middleware to add security headers to responses."""

    def __init__(
        self,
        app: ASGIApp,
        security_settings: SecurityHeaderSettings,
        enable_docs: bool = False,
    ):
        """Initialize middleware with security settings; HSTS is sent only when `security_settings.hsts_enabled`."""
        super().__init__(app)
        self.security_settings = security_settings
        self.enable_docs = enable_docs

    async def dispatch(self, request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        """Add security headers to the response."""
        response = await call_next(request)
        apply_security_headers(
            response.headers,
            self.security_settings,
            enable_docs=self.enable_docs,
        )
        return response
