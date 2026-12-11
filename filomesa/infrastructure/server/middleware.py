from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.gzip import GZipMiddleware
from starlette.types import Scope

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.media_constraints import DEFAULT_REQUEST_BODY_MAX_BYTES, request_body_max_bytes
from filomesa.infrastructure.config.settings import Settings
from filomesa.infrastructure.middleware.request_body_limit import BodyLimitProvider, RequestBodyLimitMiddleware

EXPOSED_CORS_HEADERS = ["Content-Disposition", "Content-Type", "X-Chat-Export-Skipped-Media-Count"]


def generate_cors_origins(
    settings: Settings,
    dev_frontend_ports: list[int],
    dev_hosts: list[str],
) -> list[str]:
    """Generate CORS origins dynamically based on current server settings."""
    origins = list(settings.cors.origins)  # Start with configured origins

    # Add current server port to origins for same-origin requests
    current_port = settings.api.port

    # Use provided ports and hosts
    hosts = dev_hosts.copy() if dev_hosts else []

    # Add all combinations of hosts and ports
    for host in hosts:
        # Add current server port
        origin = f"http://{host}:{current_port}"
        if origin not in origins:
            origins.append(origin)

        # Add common development ports
        for port in dev_frontend_ports:
            origin = f"http://{host}:{port}"
            if origin not in origins:
                origins.append(origin)

    return origins


def _validate_cors_origins(origins: list[str], *, allow_credentials: bool) -> None:
    """Validate CORS settings before Starlette middleware is installed."""
    if allow_credentials and "*" in origins:
        raise AppException(
            ServerErrorCode.CONFIGURATION_ERROR,
            "CORS wildcard origin is not allowed when credentials are enabled",
        )


def add_cors_middleware(
    app: FastAPI,
    settings: Settings,
    dev_frontend_ports: list[int],
    dev_hosts: list[str],
) -> None:
    """Add CORS middleware to FastAPI application."""
    allow_origins = generate_cors_origins(settings, dev_frontend_ports or [], dev_hosts or [])
    _validate_cors_origins(allow_origins, allow_credentials=settings.cors.credentials)
    app.state.trusted_origins = tuple(allow_origins)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allow_origins,
        allow_credentials=settings.cors.credentials,
        allow_methods=settings.cors.methods,
        allow_headers=settings.cors.headers,
        expose_headers=EXPOSED_CORS_HEADERS,
    )


def add_security_middleware(app: FastAPI, settings: Settings, enable_docs: bool = False) -> None:
    """Add security headers middleware to FastAPI application."""
    from filomesa.infrastructure.middleware.security_headers import SecurityHeadersMiddleware

    app.add_middleware(
        SecurityHeadersMiddleware,
        security_settings=settings.security_headers,
        enable_docs=enable_docs,
    )


def add_compression_middleware(app: FastAPI) -> None:
    """Add response compression for sufficiently large textual responses."""
    app.add_middleware(GZipMiddleware, minimum_size=1000)


def build_request_body_limit(file_body_paths: frozenset[str]) -> BodyLimitProvider:
    """Build the per-request body cap: the large cap for declared file routes, the default cap otherwise.

    The large cap is resolved from the settings currently installed on the app. The default cap never
    depends on settings, so raising a file entitlement cannot raise the cap of another route.
    """

    def limit_bytes(scope: Scope) -> int:
        if scope["path"] not in file_body_paths:
            return DEFAULT_REQUEST_BODY_MAX_BYTES
        settings: Settings = scope["app"].state.settings
        return request_body_max_bytes(settings.export.zip_import_max_archive_bytes)

    return limit_bytes


def add_request_body_limit_middleware(app: FastAPI, *, file_body_paths: frozenset[str]) -> None:
    """Cap request bodies before any route parses them."""
    app.add_middleware(RequestBodyLimitMiddleware, limit_bytes=build_request_body_limit(file_body_paths))
