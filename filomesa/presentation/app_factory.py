"""Application factory functions for creating FastAPI instances.

This module provides common factory functions used by both CLI and server_factory
to avoid duplication of configuration and setup logic.
"""

import os

from fastapi import FastAPI
from pydantic import BaseModel, SecretStr
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.value_objects.model_loading_stream_event import ModelLoadingStreamEvent
from filomesa.domain.value_objects.system_config import SystemConfig
from filomesa.infrastructure.config.bootstrap_settings import DatabaseBootstrapSettings
from filomesa.infrastructure.config.environment_models import (
    EnvironmentAuthSettings,
    EnvironmentRuntimeWriteSettings,
)
from filomesa.infrastructure.config.environment_settings import EnvironmentSettings
from filomesa.infrastructure.config.environment_storage import EnvironmentStorageSettings
from filomesa.infrastructure.config.settings import Settings
from filomesa.infrastructure.config.settings_composer import SettingsComposer
from filomesa.infrastructure.database.connection import DatabaseManager
from filomesa.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
from filomesa.infrastructure.server.browser_check import BrowserCheckFakeStartup
from filomesa.infrastructure.server.factory import create_app
from filomesa.presentation.config_factory import create_api_routing_config, create_app_info, create_static_file_paths
from filomesa.presentation.constants import EnvVar
from filomesa.presentation.maintenance_jobs import register_maintenance_jobs
from filomesa.presentation.recovery_sweep import run_startup_recovery_sweep
from filomesa.presentation.router_registry import register_all_routers
from filomesa.presentation.schemas.export import ChatPortableImportDocument
from filomesa.presentation.schemas.responses.model_catalog import RunningModelsStreamEvent
from filomesa.usecase.system_config import GetSystemConfigUseCase, GetSystemConfigUseCaseRequest

_SCHEMA_DATABASE_URL = "postgresql+asyncpg://schema.invalid/schema"


class CorsSettings(BaseModel):
    """CORS configuration for development mode."""

    dev_frontend_ports: list[int]
    dev_hosts: list[str]


async def load_runtime_settings(database_url: str) -> Settings:
    """Load and compose runtime settings through the Unit of Work boundary."""
    db_manager = DatabaseManager(database_url)

    def session_factory() -> AsyncSession:
        return AsyncSession(db_manager.engine)

    try:
        environment = EnvironmentSettings()  # pyright: ignore[reportCallIssue]  # Values come from environment.
        response = await GetSystemConfigUseCase(SqlAlchemyUnitOfWork(session_factory)).execute(
            GetSystemConfigUseCaseRequest(require_existing=True)
        )
        bootstrap = DatabaseBootstrapSettings.from_resolved_url(database_url)
        return SettingsComposer().compose(response.config, environment, bootstrap)
    finally:
        await db_manager.close()


def create_schema_settings(
    database_url: str | None = None,
    system_config: SystemConfig | None = None,
    runtime_write_epoch_token: SecretStr | None = None,
) -> Settings:
    """Create an environment-independent settings fixture for schema generation.

    The values are non-production placeholders and this factory must not be used
    to start a runtime server.

    Args:
        database_url: Optional database URL needed by database schema tooling.
        system_config: Optional database-owned values needed by initialization tooling.

    Returns:
        Settings instance suitable for schema generation only.
    """
    bootstrap = DatabaseBootstrapSettings.from_resolved_url(database_url or _SCHEMA_DATABASE_URL)
    environment = EnvironmentSettings(
        auth=EnvironmentAuthSettings(
            refresh_token_hash_pepper=SecretStr("schema-only-placeholder-00000000"),
            auth_session_token_hash_pepper=SecretStr("schema-only-session-placeholder-0"),
        ),
        runtime_write=EnvironmentRuntimeWriteSettings(
            epoch_token=runtime_write_epoch_token or SecretStr("schema-runtime-write-token-0000000000000000000"),
        ),
        storage=EnvironmentStorageSettings(
            bucket="schema-only-placeholder",
        ),
    )
    return SettingsComposer().compose(system_config or SystemConfig(), environment, bootstrap)


def parse_cors_from_env() -> CorsSettings:
    """Parse CORS settings from environment variables.

    Returns:
        CorsSettings with parsed values from environment.
    """
    dev_frontend_ports = []
    dev_frontend_ports_env = os.getenv(EnvVar.DEV_FRONTEND_PORTS)
    if dev_frontend_ports_env:
        dev_frontend_ports = [int(p.strip()) for p in dev_frontend_ports_env.split(",") if p.strip()]

    dev_hosts = []
    dev_hosts_env = os.getenv(EnvVar.DEV_HOSTS)
    if dev_hosts_env:
        dev_hosts = [h.strip() for h in dev_hosts_env.split(",") if h.strip()]

    return CorsSettings(dev_frontend_ports=dev_frontend_ports, dev_hosts=dev_hosts)


def parse_cors_from_strings(ports_str: str = "", hosts_str: str = "") -> CorsSettings:
    """Parse CORS settings from comma-separated strings.

    Args:
        ports_str: Comma-separated list of frontend ports
        hosts_str: Comma-separated list of development hosts

    Returns:
        CorsSettings with parsed values.
    """
    dev_frontend_ports = []
    if ports_str:
        dev_frontend_ports = [int(p.strip()) for p in ports_str.split(",") if p.strip()]

    dev_hosts = []
    if hosts_str:
        dev_hosts = [h.strip() for h in hosts_str.split(",") if h.strip()]

    return CorsSettings(dev_frontend_ports=dev_frontend_ports, dev_hosts=dev_hosts)


def create_app_with_routers(
    settings: Settings,
    cors_settings: CorsSettings,
    enable_docs: bool = False,
    browser_check_fake_startup: BrowserCheckFakeStartup | None = None,
) -> FastAPI:
    """Create FastAPI app with all routers registered.

    This function combines app creation, router registration, and common configuration.

    Args:
        settings: Application settings
        cors_settings: CORS configuration for development
        enable_docs: Whether to enable API documentation endpoints

    Returns:
        Configured FastAPI application instance.
    """
    app = create_app(
        settings=settings,
        enable_docs=enable_docs,
        dev_hosts=cors_settings.dev_hosts,
        dev_frontend_ports=cors_settings.dev_frontend_ports,
        app_info=create_app_info(),
        static_file_paths=create_static_file_paths(),
        api_routing_config=create_api_routing_config(),
        router_registrar=register_all_routers,
        maintenance_job_registrar=register_maintenance_jobs,
        recovery_sweep_runner=run_startup_recovery_sweep,
    )
    if browser_check_fake_startup is not None:
        app.state.browser_check_fake_startup = browser_check_fake_startup
    return app


def create_schema_app(settings: Settings | None = None) -> FastAPI:
    """Create minimal FastAPI app for OpenAPI schema generation.

    This creates an app without lifespan hooks, suitable for schema generation only.

    Args:
        settings: Optional settings. If None, uses default settings.

    Returns:
        FastAPI app configured for schema generation.
    """
    if settings is None:
        settings = create_schema_settings()

    app_info = create_app_info()
    app = FastAPI(
        title=app_info.title,
        description=app_info.description,
        version=app_info.version,
        docs_url=None,
        redoc_url=None,
        lifespan=None,  # No lifespan for schema generation
    )

    # Store minimal state for schema generation
    app.state.settings = settings

    # Register and seal the schema application's complete dispatch surface.
    route_composition = register_all_routers(app)
    route_composition.seal()

    # Custom OpenAPI schema
    from filomesa.infrastructure.openapi import create_filtered_openapi_schema

    api_routing_config = create_api_routing_config()

    def custom_openapi():
        return create_filtered_openapi_schema(
            app,
            api_routing_config.api_prefixes,
            extra_schema_models=(ChatPortableImportDocument, ModelLoadingStreamEvent, RunningModelsStreamEvent),
        )

    app.openapi = custom_openapi

    return app
