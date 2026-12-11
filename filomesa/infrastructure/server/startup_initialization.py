"""Startup service construction and infrastructure readiness checks."""

from __future__ import annotations

import inspect
from collections.abc import Awaitable, Callable
from typing import Any, NoReturn

import httpx2
from fastapi import FastAPI

from filomesa.domain.constants import SecretTokenSettings
from filomesa.domain.errors.codes import DatabaseErrorCode, MediaErrorCode, ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.database import models, runtime_database_permissions
from filomesa.infrastructure.database.runtime_write_epoch_readiness import RuntimeWriteEpochReadinessStatus
from filomesa.infrastructure.server.browser_check import BrowserCheckFakeStartup
from filomesa.infrastructure.server.maintenance_lifecycle import initialize_maintenance_services
from filomesa.infrastructure.server.startup_components import initialize_catalog, initialize_provider_registry
from filomesa.infrastructure.server.startup_database_readiness import (
    get_database_connection_startup_failure,
    get_database_installation_startup_failure,
)
from filomesa.infrastructure.server.startup_report import (
    StartupCheckId,
    StartupDetailKey,
    StartupFailure,
    StartupFailureKind,
    StartupFailureReport,
    StartupMessageKey,
    StartupSafeDetail,
    build_expected_startup_report,
    default_startup_actions,
)

type AppLoader = Callable[[FastAPI], Awaitable[Any]]
type DatabaseCheck = Callable[..., Awaitable[Any]]
type DatabaseFormatter = Callable[[Any], str]
type ProviderLoader = Callable[[FastAPI], Awaitable[list[models.ProviderConfig]]]
type ProviderRegistrar = Callable[[FastAPI, list[models.ProviderConfig]], None]


def _detail(key: StartupDetailKey, value: object) -> StartupSafeDetail:
    return StartupSafeDetail(key=key, value=str(value))


def _raise_startup_failure(report: StartupFailureReport, message: str | None = None) -> NoReturn:
    details = "; ".join(f"{detail.key.value}={detail.value}" for detail in report.details)
    suffix = f" {details}" if details else ""
    raise StartupFailure(report, message or f"Backend startup failed ({report.message_key.value}).{suffix}")


async def initialize_services(
    app: FastAPI,
    *,
    load_litellm_catalog_settings: AppLoader,
    load_litellm_catalog_cache: AppLoader,
    load_provider_configs: ProviderLoader,
    register_providers: ProviderRegistrar,
    register_fake_provider: Callable[[FastAPI, object], None],
    check_migration: DatabaseCheck,
    format_migration: DatabaseFormatter,
    check_runtime_write_epoch: DatabaseCheck,
    format_runtime_write_epoch: DatabaseFormatter,
    format_runtime_write_epoch_unavailable: Callable[[], str],
    logger: Any,
) -> None:
    """Initialize services while converting known checks to safe reports."""
    from filomesa.infrastructure.database.connection import DatabaseManager
    from filomesa.infrastructure.database.provisioning import create_database_provisioning_manager
    from filomesa.infrastructure.providers.model_list_cache import ProviderModelListCache
    from filomesa.infrastructure.providers.provider_registry import ProviderRegistry
    from filomesa.infrastructure.security.services import (
        AuthSessionTokenSecurityService,
        PasswordSecurityService,
        RefreshTokenSecurityService,
    )
    from filomesa.infrastructure.services.chat_service_impl import ChatServiceImpl
    from filomesa.infrastructure.services.chat_stream_registry_impl import InProcessChatStreamRegistry
    from filomesa.infrastructure.services.encryption_service_impl import EncryptionServiceImpl

    initialize_maintenance_services(app)
    app.state.chat_stream_registry = InProcessChatStreamRegistry()
    app.state.db_manager = DatabaseManager(app.state.settings.database.url)
    manager = create_database_provisioning_manager(app.state.db_manager, app.state.settings)
    app.state.database_provisioning_manager = manager
    logger.info("Using the operator-provisioned database schema")

    from filomesa.infrastructure.config.auth_config import AuthConfig

    auth_settings = app.state.settings.auth
    app.state.auth_config = AuthConfig(
        access_session_expire_seconds=auth_settings.access_session_expire_seconds,
        refresh_token_expire_seconds=auth_settings.refresh_token_expire_seconds,
    )

    logger.info("Checking database connection...")
    database_failure = await get_database_connection_startup_failure(manager)
    if database_failure is not None:
        report, message = database_failure
        _raise_startup_failure(report, message)

    logger.info("Checking database migration revision...")
    migration_state = await check_migration(app.state.db_manager)
    if not migration_state.is_current:
        message = format_migration(migration_state)
        logger.error("Database migration revision mismatch. Server startup aborted. %s", message)
        details = tuple(
            _detail(key, value)
            for key, value in (
                (StartupDetailKey.MIGRATION_STATUS, migration_state.status.value),
                (StartupDetailKey.EXPECTED_REVISION, migration_state.expected_head),
                (StartupDetailKey.ACTUAL_REVISION, ",".join(migration_state.current_revisions)),
            )
        )
        report = build_expected_startup_report(
            kind=StartupFailureKind.DATABASE_MIGRATION,
            error_code=DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED,
            message_key=StartupMessageKey.DATABASE_MIGRATION,
            check_id=StartupCheckId.DATABASE_MIGRATION,
            details=details,
            actions=default_startup_actions(StartupFailureKind.DATABASE_MIGRATION),
        )
        _raise_startup_failure(report, message)
    logger.info("Database migration revision verified")

    logger.info("Verifying database schema...")
    drift = await manager.check_schema()
    if drift.has_drift:
        drift.log_all()
        logger.error("Database schema mismatch detected. Server startup aborted.")
        report = build_expected_startup_report(
            kind=StartupFailureKind.DATABASE_SCHEMA,
            error_code=DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED,
            message_key=StartupMessageKey.DATABASE_SCHEMA,
            check_id=StartupCheckId.DATABASE_SCHEMA,
            details=(_detail(StartupDetailKey.ARTIFACT_CATEGORY, "metadata"),),
            actions=default_startup_actions(StartupFailureKind.DATABASE_SCHEMA),
        )
        _raise_startup_failure(
            report,
            "The live database schema does not match the expected model definitions. "
            "Expected database baseline: current SQLModel metadata and current database artifacts. "
            f"Check logs for details. {drift.remediation_message()}",
        )
    logger.info("Database schema verified successfully")

    logger.info("Checking installation state...")
    database_installation_failure = await get_database_installation_startup_failure(manager)
    if database_installation_failure is not None:
        report, message = database_installation_failure
        _raise_startup_failure(report, message)

    logger.info("Checking runtime database permissions...")
    permission_report = await runtime_database_permissions.check_runtime_database_permissions_for_manager(
        app.state.db_manager
    )
    if not permission_report.is_ready:
        message = runtime_database_permissions.format_runtime_database_permission_failure(permission_report)
        report = build_expected_startup_report(
            kind=StartupFailureKind.DATABASE_PERMISSION,
            error_code=DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED,
            message_key=StartupMessageKey.DATABASE_PERMISSION,
            check_id=StartupCheckId.DATABASE_PERMISSION,
            details=(_detail(StartupDetailKey.DATABASE_ROLE, "runtime"),),
            actions=default_startup_actions(StartupFailureKind.DATABASE_PERMISSION),
        )
        _raise_startup_failure(report, message)
    logger.info("Runtime database permissions verified")

    logger.info("Checking runtime write epoch readiness...")
    try:
        readiness = await check_runtime_write_epoch(
            app.state.db_manager,
            epoch_token=app.state.settings.runtime_write.epoch_token,
        )
    except AppException as error:
        logger.error("Runtime write epoch readiness failed. Server startup aborted. %s", error)
        report = build_expected_startup_report(
            kind=StartupFailureKind.RUNTIME_WRITE_EPOCH,
            error_code=error.error_code,
            message_key=StartupMessageKey.RUNTIME_WRITE_EPOCH,
            check_id=StartupCheckId.RUNTIME_WRITE_EPOCH,
            details=(_detail(StartupDetailKey.RUNTIME_WRITE_STATUS, "unavailable"),),
            actions=default_startup_actions(StartupFailureKind.RUNTIME_WRITE_EPOCH),
        )
        _raise_startup_failure(report, format_runtime_write_epoch_unavailable())
    if readiness.status is not RuntimeWriteEpochReadinessStatus.MATCH:
        message = format_runtime_write_epoch(readiness)
        logger.error("Runtime write epoch readiness failed. Server startup aborted. %s", message)
        report = build_expected_startup_report(
            kind=StartupFailureKind.RUNTIME_WRITE_EPOCH,
            error_code=DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED,
            message_key=StartupMessageKey.RUNTIME_WRITE_EPOCH,
            check_id=StartupCheckId.RUNTIME_WRITE_EPOCH,
            details=(_detail(StartupDetailKey.RUNTIME_WRITE_STATUS, readiness.status.value),),
            actions=default_startup_actions(StartupFailureKind.RUNTIME_WRITE_EPOCH),
        )
        _raise_startup_failure(report, message)
    logger.info("Runtime write epoch readiness verified")

    app.state.httpx_client = httpx2.AsyncClient(timeout=app.state.settings.llm_provider.timeout_seconds)
    app.state.openai_http_client = httpx2.AsyncClient()
    fake_startup_candidate = getattr(app.state, "browser_check_fake_startup", None)
    fake_startup = fake_startup_candidate if isinstance(fake_startup_candidate, BrowserCheckFakeStartup) else None
    await initialize_catalog(
        app,
        fake_startup=fake_startup,
        load_settings=load_litellm_catalog_settings,
        load_cache=load_litellm_catalog_cache,
    )

    from filomesa.infrastructure.storage.s3 import S3StorageService

    storage_settings = app.state.settings.storage
    app.state.storage_service = S3StorageService(storage_settings)
    from filomesa.infrastructure.server.media_runtime import build_image_transformer, initialize_media_runtime_state

    initialize_media_runtime_state(app.state)
    app.state.image_transformer = build_image_transformer(
        app.state.settings,
        getattr(app.state, "media_transform_client", None),
    )
    logger.info("Media storage: S3 backend (bucket=%s)", storage_settings.bucket)
    logger.info("Checking storage connectivity...")
    if not await app.state.storage_service.check_health():
        logger.error("Storage health check failed. Server startup aborted.")
        report = build_expected_startup_report(
            kind=StartupFailureKind.STORAGE,
            error_code=MediaErrorCode.STORAGE_ERROR,
            message_key=StartupMessageKey.STORAGE,
            check_id=StartupCheckId.STORAGE,
            details=(_detail(StartupDetailKey.SERVICE, "object_storage"),),
            actions=default_startup_actions(StartupFailureKind.STORAGE),
        )
        _raise_startup_failure(report, "Storage backend is not accessible. Please check storage configuration.")
    logger.info("Storage connectivity verified")
    export_job_initializer = getattr(app.state, "initialize_export_jobs", None)
    if inspect.iscoroutinefunction(export_job_initializer):
        await export_job_initializer(app)
    app.state.provider_model_list_cache = ProviderModelListCache()
    app.state.provider_registry = ProviderRegistry(app.state.provider_model_list_cache)
    await initialize_provider_registry(
        app,
        fake_startup=fake_startup,
        load_provider_configs=load_provider_configs,
        register_providers=register_providers,
        register_fake_provider=register_fake_provider,
    )
    app.state.chat_service = ChatServiceImpl(app.state.provider_registry)
    app.state.encryption_service = EncryptionServiceImpl()
    app.state.password_service = PasswordSecurityService()
    import secrets

    from filomesa.infrastructure.security.login_admission import InProcessLoginAdmission
    from filomesa.infrastructure.server.password_runtime import build_login_password_hasher, build_password_hasher

    app.state.password_hasher = build_password_hasher(app.state.settings)
    app.state.login_password_hasher = build_login_password_hasher(app.state.settings)
    app.state.dummy_password_hash = await app.state.login_password_hasher.hash_password(
        secrets.token_urlsafe(SecretTokenSettings.DUMMY_PASSWORD_HASH_ENTROPY_BYTES)
    )
    app.state.login_admission = InProcessLoginAdmission()
    pepper = app.state.settings.auth.refresh_token_hash_pepper
    if pepper is None:
        report = build_expected_startup_report(
            kind=StartupFailureKind.CONFIGURATION,
            error_code=ServerErrorCode.CONFIGURATION_ERROR,
            message_key=StartupMessageKey.CONFIGURATION,
            check_id=StartupCheckId.CONFIGURATION,
            details=(_detail(StartupDetailKey.SERVICE, "refresh_token_security"),),
            actions=default_startup_actions(StartupFailureKind.CONFIGURATION),
        )
        _raise_startup_failure(report, "FILOMESA_AUTH__REFRESH_TOKEN_HASH_PEPPER is required")
    app.state.refresh_token_service = RefreshTokenSecurityService(pepper.get_secret_value())
    app.state.auth_session_token_service = AuthSessionTokenSecurityService(
        app.state.settings.auth.auth_session_token_hash_pepper.get_secret_value()
    )
    logger.info(
        "Configured LLM provider: type=%s, base_url=%s",
        app.state.settings.llm_provider.provider_type,
        app.state.settings.llm_provider.base_url,
    )
    from filomesa.infrastructure.workflow_presets.file_repository import FileWorkflowPresetRepository

    app.state.workflow_preset_repository = FileWorkflowPresetRepository(
        presets_dir=app.state.settings.workflow_presets_dir
    )
