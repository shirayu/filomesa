"""Startup components whose behavior differs for the guarded dev fake mode."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any, NoReturn

from fastapi import FastAPI

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.system_config import LiteLLMCatalogSettings
from filomesa.infrastructure.database import models
from filomesa.infrastructure.server.startup_report import (
    StartupCheckId,
    StartupDetailKey,
    StartupFailure,
    StartupFailureKind,
    StartupFailureReport,
    StartupSafeDetail,
    build_unexpected_startup_report,
    report_from_exception,
)

type Loader = Callable[[FastAPI], Awaitable[Any]]
type ProviderLoader = Callable[[FastAPI], Awaitable[list[models.ProviderConfig]]]
type ProviderRegistrar = Callable[[FastAPI, list[models.ProviderConfig]], None]
type FakeProviderRegistrar = Callable[[FastAPI, object], None]


def _detail(key: StartupDetailKey, value: object) -> StartupSafeDetail:
    return StartupSafeDetail(key=key, value=str(value))


def _raise_startup_failure(report: StartupFailureReport) -> NoReturn:
    details = "; ".join(f"{detail.key.value}={detail.value}" for detail in report.details)
    suffix = f" {details}" if details else ""
    raise StartupFailure(report, f"Backend startup failed ({report.message_key.value}).{suffix}")


async def initialize_catalog(
    app: FastAPI,
    *,
    fake_startup: object | None,
    load_settings: Loader,
    load_cache: Loader,
) -> None:
    """Build catalog infrastructure without reading persisted state in fake mode."""
    from filomesa.infrastructure.providers.litellm_context_catalog import LiteLLMContextCatalogClient

    if fake_startup is None:
        catalog_settings = await load_settings(app)
        catalog_cache = await load_cache(app)
    else:
        catalog_settings = LiteLLMCatalogSettings()
        catalog_cache = None
    app.state.litellm_context_catalog_client = LiteLLMContextCatalogClient(
        app.state.httpx_client,
        fetch_url=catalog_settings.fetch_url,
        ttl_seconds=catalog_settings.ttl_seconds,
        initial_cache=catalog_cache,
    )


async def initialize_provider_registry(
    app: FastAPI,
    *,
    fake_startup: object | None,
    load_provider_configs: ProviderLoader,
    register_providers: ProviderRegistrar,
    register_fake_provider: FakeProviderRegistrar,
) -> None:
    """Populate the runtime registry from DB or from the guarded fake handoff."""
    try:
        if fake_startup is None:
            provider_configs = await load_provider_configs(app)
            register_providers(app, provider_configs)
        else:
            register_fake_provider(app, fake_startup)
    except AppException as error:
        _raise_startup_failure(
            report_from_exception(
                error,
                kind=StartupFailureKind.PROVIDER_CONFIGURATION,
                check_id=StartupCheckId.PROVIDER_CONFIGURATION,
            )
        )
    except Exception as error:
        _raise_startup_failure(
            build_unexpected_startup_report(
                error,
                kind=StartupFailureKind.PROVIDER_CONFIGURATION,
                check_id=StartupCheckId.PROVIDER_CONFIGURATION,
                details=(_detail(StartupDetailKey.SERVICE, "provider_configuration"),),
            )
        )
