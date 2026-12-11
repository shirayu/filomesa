from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import NoReturn

from fastapi import FastAPI

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_runtime_contract import SupervisorEvent, SupervisorState
from filomesa.domain.value_objects.runtime_supervisor import RuntimeSupervisorState
from filomesa.infrastructure.database import models
from filomesa.infrastructure.database.migrations import (
    check_runtime_database_migration_head,
    format_migration_head_failure,
)
from filomesa.infrastructure.database.runtime_write_epoch_readiness import (
    check_runtime_write_epoch_readiness_for_manager,
    format_runtime_write_epoch_failure,
    format_runtime_write_epoch_unavailable_failure,
)
from filomesa.infrastructure.logging import get_logger, resolve_log_level_override, setup_logging
from filomesa.infrastructure.server.lifecycle_providers import (
    load_litellm_catalog_cache_for_startup as _load_litellm_catalog_cache,
)
from filomesa.infrastructure.server.lifecycle_providers import (
    load_litellm_catalog_settings_for_startup as _load_litellm_catalog_settings,
)
from filomesa.infrastructure.server.lifecycle_providers import (
    load_provider_configs as _load_provider_configs,
)
from filomesa.infrastructure.server.lifecycle_providers import (
    register_fake_provider,
    register_providers,
)
from filomesa.infrastructure.server.maintenance_lifecycle import (
    start_maintenance_scheduler,
    stop_background_task_supervisor,
    stop_maintenance_scheduler,
)
from filomesa.infrastructure.server.recovery_sweep_lifecycle import run_mandatory_recovery_sweep
from filomesa.infrastructure.server.runtime_fatal_test_injector import maybe_schedule_runtime_fatal_injection
from filomesa.infrastructure.server.runtime_resource_fatal_consumer import (
    RuntimeFatalCleanupCoordinator,
)
from filomesa.infrastructure.server.runtime_resource_fatal_consumer import (
    wait_for_fatal_cleanup_to_settle as _wait_for_fatal_cleanup_to_settle,
)
from filomesa.infrastructure.server.runtime_supervisor_lock import RuntimeSupervisorLock
from filomesa.infrastructure.server.startup_initialization import initialize_services
from filomesa.infrastructure.server.startup_report import (
    StartupCheckId,
    StartupDetailKey,
    StartupFailure,
    StartupFailureKind,
    StartupFailureReport,
    StartupReportRole,
    StartupReportTransportState,
    StartupSafeDetail,
    build_unexpected_startup_report,
    report_from_exception,
    safe_startup_traceback,
    startup_report_log_fields,
)


def _detail(key: StartupDetailKey, value: object) -> StartupSafeDetail:
    """Create a report detail from a value already constrained by a check owner."""
    return StartupSafeDetail(key=key, value=str(value))


def _safe_startup_message(report: StartupFailureReport) -> str:
    """Build a short message from report fields, never from an exception string."""
    details = "; ".join(f"{detail.key.value}={detail.value}" for detail in report.details)
    if details:
        return f"Backend startup failed ({report.message_key.value}). {details}"
    return f"Backend startup failed ({report.message_key.value})."


def _startup_report_transport(app: FastAPI) -> StartupReportTransportState:
    transport = getattr(app.state, "startup_report_transport_state", None)
    if isinstance(transport, StartupReportTransportState):
        return transport
    transport = StartupReportTransportState()
    app.state.startup_report_transport_state = transport
    return transport


def _record_startup_report(app: FastAPI, report: StartupFailureReport) -> None:
    _startup_report_transport(app).record(report)


def _raise_startup_failure(report: StartupFailureReport, message: str | None = None) -> NoReturn:
    raise StartupFailure(report, message or _safe_startup_message(report))


def _register_providers(
    app: FastAPI,
    provider_configs: list[models.ProviderConfig],
) -> None:
    register_providers(app, provider_configs)


async def _initialize_services(app: FastAPI) -> None:
    await initialize_services(
        app,
        load_litellm_catalog_settings=_load_litellm_catalog_settings,
        load_litellm_catalog_cache=_load_litellm_catalog_cache,
        load_provider_configs=_load_provider_configs,
        register_providers=_register_providers,
        register_fake_provider=register_fake_provider,
        check_migration=check_runtime_database_migration_head,
        format_migration=format_migration_head_failure,
        check_runtime_write_epoch=check_runtime_write_epoch_readiness_for_manager,
        format_runtime_write_epoch=format_runtime_write_epoch_failure,
        format_runtime_write_epoch_unavailable=format_runtime_write_epoch_unavailable_failure,
        logger=get_logger(__name__),
    )


async def cleanup_services(app: FastAPI) -> tuple[str, ...]:
    """Close every initialized runtime resource and retain cleanup failures."""
    failures: list[str] = []

    async def close_async(name: str, resource: object, method_name: str) -> None:
        try:
            await getattr(resource, method_name)()
        except Exception as error:
            failures.append(f"{name}:{type(error).__name__}")

    await stop_maintenance_scheduler(app)
    await stop_background_task_supervisor(app)

    from filomesa.infrastructure.server.media_runtime import close_media_runtime_transformers

    close_media_runtime_transformers(app.state)
    if media_transform_client := getattr(app.state, "media_transform_client", None):
        await close_async("media-transform-client", media_transform_client, "aclose")
    if password_hasher := getattr(app.state, "password_hasher", None):
        try:
            password_hasher.close()
        except Exception as error:
            failures.append(f"password-hasher:{type(error).__name__}")
    if login_password_hasher := getattr(app.state, "login_password_hasher", None):
        try:
            login_password_hasher.close()
        except Exception as error:
            failures.append(f"login-password-hasher:{type(error).__name__}")
    if httpx_client := getattr(app.state, "httpx_client", None):
        await close_async("httpx-client", httpx_client, "aclose")
    if openai_http_client := getattr(app.state, "openai_http_client", None):
        await close_async("openai-http-client", openai_http_client, "aclose")
    if db_manager := getattr(app.state, "db_manager", None):
        await close_async("database", db_manager, "close")
    return tuple(failures)


def publish_supervisor(app: FastAPI, supervisor: RuntimeSupervisorState) -> None:
    """Publish the latest supervisor snapshot; readiness/new-serve gating reads `runtime_ready`."""
    app.state.runtime_supervisor_state = supervisor
    app.state.runtime_ready = supervisor.ready


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    """Application lifespan handler."""
    setup_logging(
        log_level=resolve_log_level_override(app.state.settings.logging.level),
        log_format=app.state.settings.logging.format,
    )
    logger = get_logger(__name__)
    logger.info("Starting filomesa application")

    supervisor_lock = RuntimeSupervisorLock()
    app.state.runtime_supervisor_lock = supervisor_lock
    app.state.runtime_fatal_consumer = RuntimeFatalCleanupCoordinator(
        app=app,
        lock=supervisor_lock,
        cleanup_timeout_seconds=app.state.settings.maintenance.shutdown_grace_seconds,
    )

    supervisor = await supervisor_lock.consume(SupervisorEvent.START)
    publish_supervisor(app, supervisor)
    try:
        try:
            await _initialize_services(app)
        except StartupFailure:
            raise
        except Exception as error:
            report = build_unexpected_startup_report(
                error,
                kind=StartupFailureKind.INTERNAL,
                check_id=StartupCheckId.INTERNAL,
                details=(_detail(StartupDetailKey.SERVICE, "startup_internal"),),
            )
            _raise_startup_failure(report)
        try:
            await run_mandatory_recovery_sweep(app)
        except StartupFailure:
            raise
        except Exception as error:
            report = report_from_exception(
                error,
                kind=StartupFailureKind.RECOVERY,
                check_id=StartupCheckId.RECOVERY,
                details=(_detail(StartupDetailKey.SERVICE, "mandatory_recovery"),),
            )
            safe_message = error.message if isinstance(error, AppException) and error.message is not None else None
            _raise_startup_failure(report, safe_message)
    except Exception as error:
        report = report_from_exception(error)
        _record_startup_report(app, report)
        logger.error(
            "Backend startup failed",
            extra={
                "startup_report": startup_report_log_fields(report),
                "startup_traceback": safe_startup_traceback(error),
            },
        )
        supervisor = await supervisor_lock.consume(
            SupervisorEvent.STARTUP_FAILED,
            cause=getattr(error, "cause_identity", type(error).__name__),
        )
        publish_supervisor(app, supervisor)
        for cleanup_failure in await cleanup_services(app):
            cleanup_error = RuntimeError(cleanup_failure)
            cleanup_report = build_unexpected_startup_report(
                cleanup_error,
                kind=StartupFailureKind.CLEANUP,
                check_id=StartupCheckId.CLEANUP,
                details=(_detail(StartupDetailKey.SERVICE, cleanup_failure.split(":", 1)[0]),),
                role=StartupReportRole.SECONDARY,
            )
            _record_startup_report(app, cleanup_report)
            logger.error(
                "Backend startup cleanup failed",
                extra={"startup_report": startup_report_log_fields(cleanup_report)},
            )
            supervisor = await supervisor_lock.consume(SupervisorEvent.RUNTIME_FATAL, cause=cleanup_failure)
        supervisor = await supervisor_lock.consume(SupervisorEvent.SHUTDOWN_COMPLETE, resource_count=0)
        publish_supervisor(app, supervisor)
        raise
    supervisor = await supervisor_lock.consume(SupervisorEvent.STARTUP_SUCCEEDED)
    publish_supervisor(app, supervisor)
    start_maintenance_scheduler(app)
    maybe_schedule_runtime_fatal_injection(app)

    yield

    supervisor = await supervisor_lock.consume(SupervisorEvent.STOP)
    publish_supervisor(app, supervisor)
    if supervisor.state in (SupervisorState.FAILED_START, SupervisorState.FAILED_RUNTIME):
        await _wait_for_fatal_cleanup_to_settle(app)
        return
    logger.info("Shutting down filomesa application")
    for cleanup_failure in await cleanup_services(app):
        supervisor = await supervisor_lock.consume(SupervisorEvent.RUNTIME_FATAL, cause=cleanup_failure)
    supervisor = await supervisor_lock.consume(SupervisorEvent.SHUTDOWN_COMPLETE, resource_count=0)
    publish_supervisor(app, supervisor)
