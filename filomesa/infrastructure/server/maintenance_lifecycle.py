"""Maintenance scheduler lifecycle wiring."""

import inspect

from fastapi import FastAPI

from filomesa.infrastructure.logging import get_logger
from filomesa.infrastructure.server.startup_report import (
    StartupCheckId,
    StartupDetailKey,
    StartupDisposition,
    StartupFailureKind,
    StartupSafeDetail,
    build_unexpected_startup_report,
    startup_report_log_fields,
)


def dispatch_maintenance_jobs(app: FastAPI) -> None:
    """Invoke the presentation-composed job registrar via app.state."""
    scheduler = getattr(app.state, "maintenance_scheduler", None)
    if scheduler is None:
        return

    registrar = getattr(app.state, "maintenance_job_registrar", None)
    if registrar is not None:
        registrar(app, scheduler)


def initialize_maintenance_services(app: FastAPI) -> None:
    from filomesa.infrastructure.maintenance.scheduler import InProcessMaintenanceScheduler
    from filomesa.infrastructure.maintenance.supervisor import BackgroundTaskSupervisor

    maintenance_settings = app.state.settings.maintenance
    shutdown_grace_seconds = float(maintenance_settings.shutdown_grace_seconds)
    app.state.background_task_supervisor = BackgroundTaskSupervisor(
        shutdown_grace_seconds=shutdown_grace_seconds,
    )
    app.state.maintenance_scheduler = InProcessMaintenanceScheduler(
        shutdown_grace_seconds=shutdown_grace_seconds,
    )


def start_maintenance_scheduler(app: FastAPI) -> None:
    logger = get_logger(__name__)
    maintenance_settings = app.state.settings.maintenance
    scheduler = getattr(app.state, "maintenance_scheduler", None)
    if scheduler is None:
        logger.warning("Maintenance scheduler is not initialized; skipping startup.")
        return

    if not maintenance_settings.enabled:
        logger.info("Maintenance scheduler is disabled by configuration.")
        return

    try:
        dispatch_maintenance_jobs(app)
        scheduler.start()
        logger.info("Maintenance scheduler started.")
    except Exception as error:
        report = build_unexpected_startup_report(
            error,
            kind=StartupFailureKind.MAINTENANCE,
            check_id=StartupCheckId.MAINTENANCE,
            details=(StartupSafeDetail(key=StartupDetailKey.SERVICE, value="maintenance_scheduler"),),
            disposition=StartupDisposition.DEGRADED,
        )
        logger.error("Maintenance scheduler failed to start", extra=startup_report_log_fields(report))


async def stop_maintenance_scheduler(app: FastAPI) -> None:
    logger = get_logger(__name__)
    if hasattr(app.state, "maintenance_scheduler"):
        logger.info("Stopping maintenance scheduler...")
        try:
            await app.state.maintenance_scheduler.stop()
            logger.info("Maintenance scheduler stopped.")
        except Exception as e:
            logger.error(f"Error stopping maintenance scheduler: {e}")


async def stop_background_task_supervisor(app: FastAPI) -> None:
    logger = get_logger(__name__)
    if hasattr(app.state, "background_task_supervisor"):
        logger.info("Stopping background task supervisor...")
        try:
            await app.state.background_task_supervisor.stop()
            logger.info("Background task supervisor stopped.")
        except Exception as e:
            logger.error(f"Error stopping background task supervisor: {e}")
    runner = getattr(app.state, "export_job_runner", None)
    runner_stop = getattr(runner, "stop", None)
    if inspect.iscoroutinefunction(runner_stop):
        try:
            await runner_stop()
        except Exception as error:
            logger.error("Error stopping export job runner: %s", error)
