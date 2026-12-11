"""FastAPI application factory."""

from collections.abc import Awaitable, Callable
from typing import Protocol

from fastapi import FastAPI

from filomesa.infrastructure.config.app_config import AppInfo, StaticFilePaths
from filomesa.infrastructure.config.routing_config import APIRoutingConfig
from filomesa.infrastructure.config.settings import Settings
from filomesa.infrastructure.error_context import ErrorContextMiddleware

from .exceptions import add_exception_handlers
from .lifecycle import lifespan
from .middleware import (
    add_compression_middleware,
    add_cors_middleware,
    add_request_body_limit_middleware,
    add_security_middleware,
)
from .static_files import add_spa_middleware, add_static_file_routes


class RouteComposition(Protocol):
    add_api_route: Callable[..., None]

    def seal(self) -> object: ...  # pragma: no cover


def create_app(
    *,
    settings: Settings,
    dev_frontend_ports: list[int],
    dev_hosts: list[str],
    app_info: AppInfo,
    static_file_paths: StaticFilePaths,
    api_routing_config: APIRoutingConfig,
    recovery_sweep_runner: Callable[[FastAPI], Awaitable[object]],
    enable_docs: bool = False,
    router_registrar: Callable[[FastAPI], RouteComposition | None] | None = None,
    maintenance_job_registrar: Callable[[FastAPI, object], None] | None = None,
) -> FastAPI:
    """Create and configure FastAPI application.

    Args:
        settings: Settings instance loaded from database.
        dev_frontend_ports: List of development frontend ports for CORS.
        dev_hosts: List of development hosts for CORS.
        app_info: Application information for FastAPI configuration.
        static_file_paths: Static file paths configuration.
        api_routing_config: API routing configuration for filtering and middleware.
        enable_docs: Whether to enable OpenAPI documentation endpoints (/docs, /redoc).
        router_registrar: Function to register presentation layer routers (dependency injection).
        maintenance_job_registrar: Function to register presentation-composed maintenance jobs.
        recovery_sweep_runner: Function that runs the mandatory startup recovery sweep.

    Returns:
        Configured FastAPI application instance.
    """
    app = FastAPI(
        title=app_info.title,
        description=app_info.description,
        version=app_info.version,
        docs_url="/docs" if enable_docs else None,
        redoc_url="/redoc" if enable_docs else None,
        lifespan=lifespan,
    )

    # Store settings in app.state for lifespan and dependencies
    app.state.settings = settings
    app.state.maintenance_job_registrar = maintenance_job_registrar
    app.state.recovery_sweep_runner = recovery_sweep_runner
    add_request_body_limit_middleware(app, file_body_paths=api_routing_config.file_body_paths)
    app.add_middleware(ErrorContextMiddleware)

    # Custom OpenAPI schema to only include API paths
    from filomesa.infrastructure.openapi import create_filtered_openapi_schema

    def custom_openapi():
        return create_filtered_openapi_schema(app, api_routing_config.api_prefixes)

    app.openapi = custom_openapi

    # Add exception handlers
    add_exception_handlers(app)

    # Add middleware
    add_cors_middleware(app, settings, dev_frontend_ports, dev_hosts)
    add_security_middleware(app, settings, enable_docs)

    # Register API routers using dependency injection
    route_composition = router_registrar(app) if router_registrar else None

    # Add static file handling
    add_static_file_routes(
        (route_composition.add_api_route if route_composition is not None else app.add_api_route),
        settings,
        static_file_paths,
        api_routing_config,
        enable_docs,
    )
    if route_composition is not None:
        route_composition.seal()
    add_spa_middleware(app, settings, static_file_paths, api_routing_config, enable_docs)
    add_compression_middleware(app)

    return app
