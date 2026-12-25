"""Response-mapping helpers shared by the admin settings endpoints."""

import asyncio

from sqlalchemy.engine import make_url
from starlette.datastructures import State

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.infrastructure.config.settings import Settings
from filomesa.presentation.schemas.responses.admin import (
    AuthSettingsResponse,
    ChatStreamingSettingsResponse,
    CorsSettingsResponse,
    DatabaseSettingsResponse,
    ExportLimitSettingsResponse,
    LiteLLMCatalogSettingsResponse,
    LLMProviderSettingsResponse,
    LoggingSettingsResponse,
    MediaSettingsResponse,
    ModelSelectorSettingsResponse,
    SecuritySettingsResponse,
    SettingApplyState,
    SystemSettingsResponse,
)
from filomesa.presentation.schemas.responses.maintenance import (
    CleanupExpiredBrowserCheckUsersJobSettingsResponse,
    CleanupExpiredPendingMediaJobSettingsResponse,
    CleanupExpiredRuntimeRecordsJobSettingsResponse,
    CleanupExpiredTemporaryAssetsJobSettingsResponse,
    CleanupOldSessionsJobSettingsResponse,
    CleanupOrphanedMediaJobSettingsResponse,
    ImageTransformerSettingsResponse,
    MaintenanceSettingsResponse,
    ModelLeaseSchedulerJobSettingsResponse,
    PasswordHasherSettingsResponse,
    ScanMediaIntegrityJobSettingsResponse,
)
from filomesa.usecase.system_config import SystemConfig


def get_admin_settings_update_lock(state: State) -> asyncio.Lock:
    lock = getattr(state, "admin_settings_update_lock", None)
    if lock is None:
        lock = asyncio.Lock()
        state.admin_settings_update_lock = lock
    if not isinstance(lock, asyncio.Lock):
        raise AppException(ServerErrorCode.INTERNAL_ERROR, "admin settings update lock has an invalid type")
    return lock


def build_database_settings_response(database_url: str) -> DatabaseSettingsResponse:
    url = make_url(database_url)
    return DatabaseSettingsResponse(
        drivername=url.drivername,
        host=url.host,
        port=url.port,
        database=url.database,
    )


def build_system_settings_response(
    config: SystemConfig,
    settings: Settings,
) -> SystemSettingsResponse:
    """Map domain system configuration into response schema."""
    return SystemSettingsResponse(
        cors=CorsSettingsResponse(
            origins=config.cors.origins,
            credentials=config.cors.credentials,
            methods=config.cors.methods,
            headers=config.cors.headers,
        ),
        logging=LoggingSettingsResponse(
            level=config.logging.level,
            format=config.logging.format,
        ),
        llm_provider=LLMProviderSettingsResponse(
            provider_type=config.llm_provider.provider_type,
            base_url=config.llm_provider.base_url,
            api_key="***" if config.llm_provider.api_key else None,  # Mask API key for security
            timeout_seconds=config.llm_provider.timeout_seconds,
            model_management_url=config.llm_provider.model_management_url,
            stream_first_token_timeout_seconds=config.llm_provider.stream_first_token_timeout_seconds,
            stream_inter_chunk_timeout_seconds=config.llm_provider.stream_inter_chunk_timeout_seconds,
        ),
        chat_streaming=ChatStreamingSettingsResponse(
            abort_persist_timeout_seconds=config.chat_streaming.abort_persist_timeout_seconds,
        ),
        database=build_database_settings_response(settings.database.url),
        auth=AuthSettingsResponse(
            access_session_expire_seconds=config.auth.access_session_expire_seconds,
            refresh_token_expire_seconds=settings.auth.refresh_token_expire_seconds,
            cookie_secure=settings.auth.cookie_secure,
            cookie_same_site=settings.auth.cookie_same_site,
            cookie_domain=settings.auth.cookie_domain,
        ),
        security=SecuritySettingsResponse(
            x_content_type_options=config.security_headers.x_content_type_options,
            referrer_policy=config.security_headers.referrer_policy,
            content_security_policy=config.security_headers.content_security_policy,
        ),
        media=build_media_settings_response(config, settings),
        export=ExportLimitSettingsResponse.model_validate(config.export.model_dump(mode="python")),
        media_cleanup_policy=config.media_cleanup_policy,
        model_selector=ModelSelectorSettingsResponse.model_validate(config.model_selector.model_dump(mode="python")),
        llm_catalog=LiteLLMCatalogSettingsResponse.model_validate(config.llm_catalog.model_dump(mode="python")),
        maintenance=build_maintenance_settings_response(settings),
    )


def _setting_apply_state(*, configured: object, active: object) -> SettingApplyState:
    return SettingApplyState.APPLIED if configured == active else SettingApplyState.PENDING_RESTART


def build_media_settings_response(config: SystemConfig, settings: Settings) -> MediaSettingsResponse:
    """Map media settings, comparing configured vs. active values per display group."""
    configured, active = config.media, settings.media
    return MediaSettingsResponse(
        client_image_resize_policy=configured.client_image_resize_policy,
        active_client_image_resize_policy=active.client_image_resize_policy,
        client_image_resize_apply_state=_setting_apply_state(
            configured=configured.client_image_resize_policy,
            active=active.client_image_resize_policy,
        ),
        client_image_resize_max_side_px=configured.client_image_resize_max_side_px,
        active_client_image_resize_max_side_px=active.client_image_resize_max_side_px,
        client_image_resize_max_bytes=configured.client_image_resize_max_bytes,
        active_client_image_resize_max_bytes=active.client_image_resize_max_bytes,
        client_image_resize_avif_quality_ratio=configured.client_image_resize_avif_quality_ratio,
        active_client_image_resize_avif_quality_ratio=active.client_image_resize_avif_quality_ratio,
        client_image_resize_strategy_apply_state=_setting_apply_state(
            configured=(
                configured.client_image_resize_max_side_px,
                configured.client_image_resize_max_bytes,
                configured.client_image_resize_avif_quality_ratio,
            ),
            active=(
                active.client_image_resize_max_side_px,
                active.client_image_resize_max_bytes,
                active.client_image_resize_avif_quality_ratio,
            ),
        ),
        small_image_quality_threshold_bytes=configured.small_image_quality_threshold_bytes,
        active_small_image_quality_threshold_bytes=active.small_image_quality_threshold_bytes,
        small_image_quality=configured.small_image_quality,
        active_small_image_quality=active.small_image_quality,
        small_image_quality_apply_state=_setting_apply_state(
            configured=(
                configured.small_image_quality_threshold_bytes,
                configured.small_image_quality,
            ),
            active=(
                active.small_image_quality_threshold_bytes,
                active.small_image_quality,
            ),
        ),
        message_text_max_bytes=configured.message_text_max_bytes,
        active_message_text_max_bytes=active.message_text_max_bytes,
        message_text_apply_state=_setting_apply_state(
            configured=(configured.message_text_max_bytes,),
            active=(active.message_text_max_bytes,),
        ),
    )


def build_maintenance_settings_response(settings: Settings) -> MaintenanceSettingsResponse:
    """Map maintenance scheduler/job settings via an explicit safe allowlist.

    Every ``MaintenanceSettings`` field is public (no secrets), but the mapping
    stays field-by-field instead of ``model_dump()`` so a future field addition
    must be reviewed and explicitly wired here; see the reviewed field inventory
    test that asserts this stays in sync with the ``MaintenanceSettings`` source.
    """
    maintenance = settings.maintenance
    return MaintenanceSettingsResponse(
        enabled=maintenance.enabled,
        shutdown_grace_seconds=maintenance.shutdown_grace_seconds,
        export_job_heartbeat_interval_seconds=maintenance.export_job_heartbeat_interval_seconds,
        export_job_stale_after_seconds=maintenance.export_job_stale_after_seconds,
        image_transformer=ImageTransformerSettingsResponse(
            max_workers=maintenance.image_transformer.max_workers,
            queue_limit=maintenance.image_transformer.queue_limit,
            acquire_timeout=maintenance.image_transformer.acquire_timeout,
            transform_timeout=maintenance.image_transformer.transform_timeout,
        ),
        password_hasher=PasswordHasherSettingsResponse(
            max_workers=maintenance.password_hasher.max_workers,
            queue_limit=maintenance.password_hasher.queue_limit,
            acquire_timeout=maintenance.password_hasher.acquire_timeout,
            call_timeout=maintenance.password_hasher.call_timeout,
        ),
        cleanup_old_sessions=CleanupOldSessionsJobSettingsResponse(
            enabled=maintenance.cleanup_old_sessions.enabled,
            interval_seconds=maintenance.cleanup_old_sessions.interval_seconds,
            startup_delay_seconds=maintenance.cleanup_old_sessions.startup_delay_seconds,
            timeout_seconds=maintenance.cleanup_old_sessions.timeout_seconds,
            batch_limit=maintenance.cleanup_old_sessions.batch_limit,
            retention_days=maintenance.cleanup_old_sessions.retention_days,
        ),
        cleanup_expired_pending_media=CleanupExpiredPendingMediaJobSettingsResponse(
            enabled=maintenance.cleanup_expired_pending_media.enabled,
            interval_seconds=maintenance.cleanup_expired_pending_media.interval_seconds,
            startup_delay_seconds=maintenance.cleanup_expired_pending_media.startup_delay_seconds,
            timeout_seconds=maintenance.cleanup_expired_pending_media.timeout_seconds,
            pending_retention_seconds=maintenance.cleanup_expired_pending_media.pending_retention_seconds,
            page_limit=maintenance.cleanup_expired_pending_media.page_limit,
            expired_pending_warning_threshold=(
                maintenance.cleanup_expired_pending_media.expired_pending_warning_threshold
            ),
        ),
        scan_media_integrity=ScanMediaIntegrityJobSettingsResponse(
            enabled=maintenance.scan_media_integrity.enabled,
            interval_seconds=maintenance.scan_media_integrity.interval_seconds,
            startup_delay_seconds=maintenance.scan_media_integrity.startup_delay_seconds,
            timeout_seconds=maintenance.scan_media_integrity.timeout_seconds,
            scan_max_pages=maintenance.scan_media_integrity.scan_max_pages,
            page_limit=maintenance.scan_media_integrity.page_limit,
        ),
        cleanup_orphaned_media=CleanupOrphanedMediaJobSettingsResponse(
            enabled=maintenance.cleanup_orphaned_media.enabled,
            interval_seconds=maintenance.cleanup_orphaned_media.interval_seconds,
            startup_delay_seconds=maintenance.cleanup_orphaned_media.startup_delay_seconds,
            timeout_seconds=maintenance.cleanup_orphaned_media.timeout_seconds,
            candidate_page_limit=maintenance.cleanup_orphaned_media.candidate_page_limit,
            claim_batch_limit=maintenance.cleanup_orphaned_media.claim_batch_limit,
            claim_retry_seconds=maintenance.cleanup_orphaned_media.claim_retry_seconds,
            orphaned_warning_threshold=maintenance.cleanup_orphaned_media.orphaned_warning_threshold,
        ),
        cleanup_expired_temporary_assets=CleanupExpiredTemporaryAssetsJobSettingsResponse(
            enabled=maintenance.cleanup_expired_temporary_assets.enabled,
            interval_seconds=maintenance.cleanup_expired_temporary_assets.interval_seconds,
            startup_delay_seconds=maintenance.cleanup_expired_temporary_assets.startup_delay_seconds,
            timeout_seconds=maintenance.cleanup_expired_temporary_assets.timeout_seconds,
            batch_size=maintenance.cleanup_expired_temporary_assets.batch_size,
        ),
        cleanup_expired_browser_check_users=CleanupExpiredBrowserCheckUsersJobSettingsResponse(
            enabled=maintenance.cleanup_expired_browser_check_users.enabled,
            interval_seconds=maintenance.cleanup_expired_browser_check_users.interval_seconds,
            startup_delay_seconds=maintenance.cleanup_expired_browser_check_users.startup_delay_seconds,
            timeout_seconds=maintenance.cleanup_expired_browser_check_users.timeout_seconds,
            batch_size=maintenance.cleanup_expired_browser_check_users.batch_size,
        ),
        cleanup_expired_runtime_records=CleanupExpiredRuntimeRecordsJobSettingsResponse(
            enabled=maintenance.cleanup_expired_runtime_records.enabled,
            interval_seconds=maintenance.cleanup_expired_runtime_records.interval_seconds,
            startup_delay_seconds=maintenance.cleanup_expired_runtime_records.startup_delay_seconds,
            timeout_seconds=maintenance.cleanup_expired_runtime_records.timeout_seconds,
            batch_limit=maintenance.cleanup_expired_runtime_records.batch_limit,
            device_info_retention_days=maintenance.cleanup_expired_runtime_records.device_info_retention_days,
            model_lease_retention_days=maintenance.cleanup_expired_runtime_records.model_lease_retention_days,
            auth_session_retention_days=maintenance.cleanup_expired_runtime_records.auth_session_retention_days,
        ),
        model_lease_scheduler=ModelLeaseSchedulerJobSettingsResponse(
            enabled=maintenance.model_lease_scheduler.enabled,
            interval_seconds=maintenance.model_lease_scheduler.interval_seconds,
            startup_delay_seconds=maintenance.model_lease_scheduler.startup_delay_seconds,
            timeout_seconds=maintenance.model_lease_scheduler.timeout_seconds,
        ),
    )
