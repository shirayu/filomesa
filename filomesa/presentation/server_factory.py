import logging

from fastapi import FastAPI

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.config.bootstrap_settings import DatabaseBootstrapSettings
from filomesa.infrastructure.config.settings import run_async
from filomesa.infrastructure.server.startup_report import (
    StartupCheckId,
    StartupDetailKey,
    StartupFailureKind,
    StartupSafeDetail,
    report_from_exception,
    safe_startup_traceback,
    startup_report_log_fields,
)
from filomesa.presentation.app_factory import create_app_with_routers, load_runtime_settings, parse_cors_from_env
from filomesa.presentation.constants import EnvVar

logger = logging.getLogger(__name__)


def create_app_factory() -> FastAPI:
    """Factory function for uvicorn --factory option (reload mode).

    Loads configuration from the database. Fails fast if the database is
    unavailable or misconfigured — no fallback to defaults.
    """
    try:
        try:
            database_url = DatabaseBootstrapSettings().database_url  # pyright: ignore[reportCallIssue]  # loaded from env/file
        except ValueError as exc:
            raise AppException(
                ServerErrorCode.CONFIGURATION_ERROR,
                message=f"{EnvVar.DATABASE_URL} or its owner-only file is required",
            ) from exc
        settings = run_async(lambda: load_runtime_settings(database_url))
        logger.info("Loaded application settings from database for reload server")
        cors_settings = parse_cors_from_env()
        return create_app_with_routers(
            settings=settings,
            cors_settings=cors_settings,
            enable_docs=True,
        )
    except Exception as error:
        report = report_from_exception(
            error,
            kind=StartupFailureKind.CONFIGURATION,
            check_id=StartupCheckId.CONFIGURATION,
            details=(StartupSafeDetail(key=StartupDetailKey.ENVIRONMENT_CLASS, value="reload_worker"),),
        )
        logger.error(
            "Backend startup failed",
            extra={
                "startup_report": startup_report_log_fields(report),
                "startup_traceback": safe_startup_traceback(error),
            },
        )
        raise
