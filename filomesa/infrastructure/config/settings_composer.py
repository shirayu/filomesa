"""Explicit composition of runtime settings from their owning sources."""

from filomesa.domain.constants import SystemConfigDefaults
from filomesa.domain.value_objects.system_config import MediaSettings, SystemConfig
from filomesa.infrastructure.config.bootstrap_settings import DatabaseBootstrapSettings
from filomesa.infrastructure.config.bounded_offload import ImageTransformerSettings, PasswordHasherSettings
from filomesa.infrastructure.config.environment_settings import EnvironmentSettings
from filomesa.infrastructure.config.maintenance import (
    CleanupExpiredBrowserCheckUsersJobSettings,
    CleanupExpiredPendingMediaJobSettings,
    CleanupExpiredRuntimeRecordsJobSettings,
    CleanupExpiredTemporaryAssetsJobSettings,
    CleanupOldSessionsJobSettings,
    CleanupOrphanedMediaJobSettings,
    MaintenanceSettings,
    ModelLeaseSchedulerJobSettings,
    ScanMediaIntegrityJobSettings,
)
from filomesa.infrastructure.config.media_delivery_origin import derive_media_delivery_origin
from filomesa.infrastructure.config.models import (
    ApiSettings,
    AuthSettings,
    ChatStreamingSettings,
    CorsSettings,
    DatabaseSettings,
    LLMProviderSettings,
    LoggingSettings,
    RuntimeWriteSettings,
    SecurityHeaderSettings,
    Settings,
)
from filomesa.infrastructure.config.storage_settings import map_environment_storage_settings


def _effective_content_security_policy(stored_policy: str) -> str:
    """Map exact old default snapshots to their effective policy; retain customized policies."""
    if stored_policy == SystemConfigDefaults.PREVIOUS_SECURITY_CONTENT_SECURITY_POLICY:
        return SystemConfigDefaults.PREVIOUS_EFFECTIVE_SECURITY_CONTENT_SECURITY_POLICY
    if stored_policy == SystemConfigDefaults.HASH_ALLOWLIST_SECURITY_CONTENT_SECURITY_POLICY:
        return SystemConfigDefaults.SECURITY_CONTENT_SECURITY_POLICY
    return stored_policy


class SettingsComposer:
    """Build the final runtime settings from explicit typed sources."""

    def compose(
        self,
        system_config: SystemConfig,
        environment: EnvironmentSettings,
        bootstrap: DatabaseBootstrapSettings,
    ) -> Settings:
        """Select every final setting from its declared owner."""
        allow_insecure_media_http = environment.security_headers.allow_insecure_media_http
        if allow_insecure_media_http is None:
            allow_insecure_media_http = not environment.auth.cookie_secure

        return Settings(
            api=ApiSettings(
                host=environment.api.host,
                port=environment.api.port,
            ),
            media_transform_endpoint=environment.media_transform_endpoint,
            cors=CorsSettings(
                origins=system_config.cors.origins,
                credentials=system_config.cors.credentials,
                methods=system_config.cors.methods,
                headers=system_config.cors.headers,
            ),
            security_headers=SecurityHeaderSettings(
                x_content_type_options=system_config.security_headers.x_content_type_options,
                referrer_policy=system_config.security_headers.referrer_policy,
                content_security_policy=_effective_content_security_policy(
                    system_config.security_headers.content_security_policy
                ),
                allow_insecure_media_http=allow_insecure_media_http,
                media_delivery_origin=derive_media_delivery_origin(
                    endpoint_url=environment.storage.endpoint_url,
                    bucket=environment.storage.bucket,
                ),
                hsts_enabled=environment.security_headers.hsts_enabled,
            ),
            llm_provider=LLMProviderSettings(
                provider_type=system_config.llm_provider.provider_type,
                base_url=system_config.llm_provider.base_url,
                api_key=system_config.llm_provider.api_key,
                timeout_seconds=system_config.llm_provider.timeout_seconds,
                model_management_url=system_config.llm_provider.model_management_url,
                stream_first_token_timeout_seconds=system_config.llm_provider.stream_first_token_timeout_seconds,
                stream_inter_chunk_timeout_seconds=system_config.llm_provider.stream_inter_chunk_timeout_seconds,
            ),
            logging=LoggingSettings(
                level=system_config.logging.level,
                format=system_config.logging.format,
            ),
            database=DatabaseSettings(url=bootstrap.database_url),
            auth=AuthSettings(
                access_session_expire_seconds=system_config.auth.access_session_expire_seconds,
                refresh_token_expire_seconds=environment.auth.refresh_token_expire_seconds,
                cookie_secure=environment.auth.cookie_secure,
                cookie_same_site=environment.auth.cookie_same_site,
                cookie_domain=environment.auth.cookie_domain,
                refresh_token_hash_pepper=environment.auth.refresh_token_hash_pepper,
                auth_session_token_hash_pepper=environment.auth.auth_session_token_hash_pepper,
            ),
            storage=map_environment_storage_settings(environment.storage),
            export=system_config.export,
            chat_streaming=ChatStreamingSettings(
                abort_persist_timeout_seconds=system_config.chat_streaming.abort_persist_timeout_seconds,
            ),
            runtime_write=RuntimeWriteSettings(epoch_token=environment.runtime_write.epoch_token),
            maintenance=self._compose_maintenance(system_config, environment),
            maintenance_execution=system_config.maintenance,
            media=MediaSettings(
                client_image_resize_policy=system_config.media.client_image_resize_policy,
                client_image_resize_max_side_px=system_config.media.client_image_resize_max_side_px,
                client_image_resize_max_bytes=system_config.media.client_image_resize_max_bytes,
                client_image_resize_avif_quality_ratio=system_config.media.client_image_resize_avif_quality_ratio,
                small_image_quality_threshold_bytes=system_config.media.small_image_quality_threshold_bytes,
                small_image_quality=system_config.media.small_image_quality,
                message_text_max_bytes=system_config.media.message_text_max_bytes,
            ),
            environment=environment.environment,
            error_debug_details_enabled=environment.error_debug_details_enabled,
            workflow_presets_dir=environment.workflow_presets_dir,
        )

    def _compose_maintenance(
        self, system_config: SystemConfig, environment: EnvironmentSettings
    ) -> MaintenanceSettings:
        source = environment.maintenance
        execution = system_config.maintenance
        return MaintenanceSettings(
            enabled=source.enabled,
            shutdown_grace_seconds=source.shutdown_grace_seconds,
            export_job_heartbeat_interval_seconds=source.export_job_heartbeat_interval_seconds,
            export_job_stale_after_seconds=source.export_job_stale_after_seconds,
            image_transformer=ImageTransformerSettings(
                max_workers=source.image_transformer.max_workers,
                queue_limit=source.image_transformer.queue_limit,
                acquire_timeout=source.image_transformer.acquire_timeout,
                transform_timeout=source.image_transformer.transform_timeout,
            ),
            password_hasher=PasswordHasherSettings(
                max_workers=source.password_hasher.max_workers,
                queue_limit=source.password_hasher.queue_limit,
                acquire_timeout=source.password_hasher.acquire_timeout,
                call_timeout=source.password_hasher.call_timeout,
            ),
            cleanup_old_sessions=CleanupOldSessionsJobSettings(
                enabled=source.cleanup_old_sessions.enabled,
                interval_seconds=source.cleanup_old_sessions.interval_seconds,
                startup_delay_seconds=source.cleanup_old_sessions.startup_delay_seconds,
                timeout_seconds=source.cleanup_old_sessions.timeout_seconds,
                batch_limit=execution.cleanup_old_sessions.batch_limit,
                retention_days=execution.cleanup_old_sessions.retention_days,
            ),
            cleanup_expired_pending_media=CleanupExpiredPendingMediaJobSettings(
                enabled=source.cleanup_expired_pending_media.enabled,
                interval_seconds=source.cleanup_expired_pending_media.interval_seconds,
                startup_delay_seconds=source.cleanup_expired_pending_media.startup_delay_seconds,
                timeout_seconds=source.cleanup_expired_pending_media.timeout_seconds,
                pending_retention_seconds=execution.cleanup_expired_pending_media.pending_retention_seconds,
                page_limit=execution.cleanup_expired_pending_media.page_limit,
                expired_pending_warning_threshold=(
                    execution.cleanup_expired_pending_media.expired_pending_warning_threshold
                ),
            ),
            scan_media_integrity=ScanMediaIntegrityJobSettings(
                enabled=source.scan_media_integrity.enabled,
                interval_seconds=source.scan_media_integrity.interval_seconds,
                startup_delay_seconds=source.scan_media_integrity.startup_delay_seconds,
                timeout_seconds=source.scan_media_integrity.timeout_seconds,
                scan_max_pages=execution.scan_media_integrity.scan_max_pages,
                page_limit=execution.scan_media_integrity.page_limit,
            ),
            cleanup_orphaned_media=CleanupOrphanedMediaJobSettings(
                enabled=source.cleanup_orphaned_media.enabled,
                interval_seconds=source.cleanup_orphaned_media.interval_seconds,
                startup_delay_seconds=source.cleanup_orphaned_media.startup_delay_seconds,
                timeout_seconds=source.cleanup_orphaned_media.timeout_seconds,
                candidate_page_limit=execution.cleanup_orphaned_media.candidate_page_limit,
                claim_batch_limit=execution.cleanup_orphaned_media.claim_batch_limit,
                claim_retry_seconds=execution.cleanup_orphaned_media.claim_retry_seconds,
                orphaned_warning_threshold=execution.cleanup_orphaned_media.orphaned_warning_threshold,
            ),
            cleanup_expired_temporary_assets=CleanupExpiredTemporaryAssetsJobSettings(
                enabled=source.cleanup_expired_temporary_assets.enabled,
                interval_seconds=source.cleanup_expired_temporary_assets.interval_seconds,
                startup_delay_seconds=source.cleanup_expired_temporary_assets.startup_delay_seconds,
                timeout_seconds=source.cleanup_expired_temporary_assets.timeout_seconds,
                batch_size=execution.cleanup_expired_temporary_assets.batch_size,
            ),
            cleanup_expired_browser_check_users=CleanupExpiredBrowserCheckUsersJobSettings(
                enabled=source.cleanup_expired_browser_check_users.enabled,
                interval_seconds=source.cleanup_expired_browser_check_users.interval_seconds,
                startup_delay_seconds=source.cleanup_expired_browser_check_users.startup_delay_seconds,
                timeout_seconds=source.cleanup_expired_browser_check_users.timeout_seconds,
                batch_size=execution.cleanup_expired_browser_check_users.batch_size,
            ),
            cleanup_expired_runtime_records=CleanupExpiredRuntimeRecordsJobSettings(
                enabled=source.cleanup_expired_runtime_records.enabled,
                interval_seconds=source.cleanup_expired_runtime_records.interval_seconds,
                startup_delay_seconds=source.cleanup_expired_runtime_records.startup_delay_seconds,
                timeout_seconds=source.cleanup_expired_runtime_records.timeout_seconds,
                batch_limit=execution.cleanup_expired_runtime_records.batch_limit,
                device_info_retention_days=execution.cleanup_expired_runtime_records.device_info_retention_days,
                model_lease_retention_days=execution.cleanup_expired_runtime_records.model_lease_retention_days,
                auth_session_retention_days=execution.cleanup_expired_runtime_records.auth_session_retention_days,
            ),
            model_lease_scheduler=ModelLeaseSchedulerJobSettings(
                enabled=source.model_lease_scheduler.enabled,
                interval_seconds=source.model_lease_scheduler.interval_seconds,
                startup_delay_seconds=source.model_lease_scheduler.startup_delay_seconds,
                timeout_seconds=source.model_lease_scheduler.timeout_seconds,
            ),
        )
