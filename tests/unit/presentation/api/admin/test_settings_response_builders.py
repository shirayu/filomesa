"""Tests for admin settings response builders."""

from __future__ import annotations

import pytest
from starlette.datastructures import State

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.model_selector_settings import (
    ContextWindowOverride,
    ModelSelectorSettings,
)
from filomesa.domain.value_objects.system_config import (
    AuthSettings,
    LiteLLMCatalogSettings,
    MediaSettings,
    SecurityHeaderSettings,
    SystemConfig,
)
from filomesa.domain.value_objects.system_config import (
    CorsSettings as DomainCorsSettings,
)
from filomesa.domain.value_objects.system_config import (
    LLMProviderSettings as DomainLLMProviderSettings,
)
from filomesa.domain.value_objects.system_config import (
    LoggingSettings as DomainLoggingSettings,
)
from filomesa.infrastructure.config.bounded_offload import ImageTransformerSettings, PasswordHasherSettings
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
from filomesa.infrastructure.config.settings import Settings
from filomesa.presentation.api.admin.settings import _response_builders as response_builders
from filomesa.presentation.schemas.responses.admin import (
    LiteLLMCatalogSettingsResponse,
    ModelSelectorSettingsResponse,
    SettingApplyState,
)
from tests.settings_factory import make_test_settings


def _create_sample_settings() -> Settings:
    return make_test_settings(host="config-host", port=8100)


def _create_sample_config() -> SystemConfig:
    return SystemConfig(
        cors=DomainCorsSettings(
            origins=["https://frontend.example.com"],
            credentials=False,
            methods=["GET", "POST", "OPTIONS"],
            headers=["Authorization", "Content-Type"],
        ),
        security_headers=SecurityHeaderSettings(
            x_content_type_options="nosniff-custom",
            referrer_policy="no-referrer",
            content_security_policy="default-src 'none'",
        ),
        llm_provider=DomainLLMProviderSettings(
            provider_type="openai_compatible",
            base_url="http://swap.service.test/v1",
            api_key=None,
            timeout_seconds=55,
            model_management_url="http://swap.service.test",
        ),
        logging=DomainLoggingSettings(level="warning", format="%(levelname)s %(message)s"),
        auth=AuthSettings(access_session_expire_seconds=1200),
        model_selector=ModelSelectorSettings(
            context_window_overrides=[ContextWindowOverride(model_id="test-model", context_window_tokens=4096)]
        ),
        llm_catalog=LiteLLMCatalogSettings(fetch_url="https://catalog.example.test/prices.json", ttl_seconds=30),
    )


def test_build_system_settings_response_maps_config_and_settings() -> None:
    config = _create_sample_config()
    settings = _create_sample_settings()

    response = response_builders.build_system_settings_response(config, settings)

    assert response.cors.origins == config.cors.origins
    assert response.cors.credentials == config.cors.credentials
    assert response.cors.methods == config.cors.methods
    assert response.cors.headers == config.cors.headers
    assert response.logging.level == config.logging.level
    assert response.llm_provider.base_url == config.llm_provider.base_url
    assert response.security.x_content_type_options == config.security_headers.x_content_type_options
    assert response.auth.access_session_expire_seconds == 1200
    assert isinstance(response.model_selector, ModelSelectorSettingsResponse)
    assert response.model_selector.model_dump(mode="json") == {
        "context_window_overrides": [{"model_id": "test-model", "context_window_tokens": 4096}]
    }
    assert isinstance(response.llm_catalog, LiteLLMCatalogSettingsResponse)
    assert response.llm_catalog.model_dump(mode="json") == {
        "fetch_url": "https://catalog.example.test/prices.json",
        "ttl_seconds": 30,
    }


def test_build_maintenance_settings_response_maps_every_public_field() -> None:
    maintenance = MaintenanceSettings(
        enabled=False,
        shutdown_grace_seconds=17,
        export_job_heartbeat_interval_seconds=19,
        export_job_stale_after_seconds=61,
        image_transformer=ImageTransformerSettings(
            max_workers=31,
            queue_limit=2,
            acquire_timeout=3.5,
            transform_timeout=4.5,
        ),
        password_hasher=PasswordHasherSettings(
            max_workers=41,
            queue_limit=3,
            acquire_timeout=5.5,
            call_timeout=6.5,
        ),
        cleanup_old_sessions=CleanupOldSessionsJobSettings(
            enabled=False,
            interval_seconds=71,
            startup_delay_seconds=7,
            timeout_seconds=8,
            batch_limit=9,
            retention_days=10,
        ),
        cleanup_expired_pending_media=CleanupExpiredPendingMediaJobSettings(
            enabled=True,
            interval_seconds=81,
            startup_delay_seconds=9,
            timeout_seconds=10,
            pending_retention_seconds=11,
            page_limit=12,
            expired_pending_warning_threshold=13,
        ),
        scan_media_integrity=ScanMediaIntegrityJobSettings(
            enabled=False,
            interval_seconds=91,
            startup_delay_seconds=11,
            timeout_seconds=12,
            scan_max_pages=13,
            page_limit=14,
        ),
        cleanup_orphaned_media=CleanupOrphanedMediaJobSettings(
            enabled=True,
            interval_seconds=101,
            startup_delay_seconds=13,
            timeout_seconds=14,
            candidate_page_limit=15,
            claim_batch_limit=16,
            claim_retry_seconds=17,
            orphaned_warning_threshold=18,
        ),
        cleanup_expired_temporary_assets=CleanupExpiredTemporaryAssetsJobSettings(
            enabled=False,
            interval_seconds=111,
            startup_delay_seconds=15,
            timeout_seconds=16,
            batch_size=17,
        ),
        cleanup_expired_browser_check_users=CleanupExpiredBrowserCheckUsersJobSettings(
            enabled=True,
            interval_seconds=116,
            startup_delay_seconds=16,
            timeout_seconds=17,
            batch_size=18,
        ),
        cleanup_expired_runtime_records=CleanupExpiredRuntimeRecordsJobSettings(
            enabled=True,
            interval_seconds=131,
            startup_delay_seconds=31,
            timeout_seconds=32,
            batch_limit=33,
            device_info_retention_days=34,
            model_lease_retention_days=35,
            auth_session_retention_days=36,
        ),
        model_lease_scheduler=ModelLeaseSchedulerJobSettings(
            enabled=True,
            interval_seconds=121,
            startup_delay_seconds=17,
            timeout_seconds=18,
        ),
    )
    settings = _create_sample_settings().model_copy(update={"maintenance": maintenance})

    response = response_builders.build_maintenance_settings_response(settings)

    assert response.model_dump() == {
        "enabled": False,
        "shutdown_grace_seconds": 17,
        "export_job_heartbeat_interval_seconds": 19,
        "export_job_stale_after_seconds": 61,
        "image_transformer": {
            "max_workers": 31,
            "queue_limit": 2,
            "acquire_timeout": 3.5,
            "transform_timeout": 4.5,
        },
        "password_hasher": {
            "max_workers": 41,
            "queue_limit": 3,
            "acquire_timeout": 5.5,
            "call_timeout": 6.5,
        },
        "cleanup_old_sessions": {
            "enabled": False,
            "interval_seconds": 71,
            "startup_delay_seconds": 7,
            "timeout_seconds": 8,
            "batch_limit": 9,
            "retention_days": 10,
        },
        "cleanup_expired_pending_media": {
            "enabled": True,
            "interval_seconds": 81,
            "startup_delay_seconds": 9,
            "timeout_seconds": 10,
            "pending_retention_seconds": 11,
            "page_limit": 12,
            "expired_pending_warning_threshold": 13,
        },
        "scan_media_integrity": {
            "enabled": False,
            "interval_seconds": 91,
            "startup_delay_seconds": 11,
            "timeout_seconds": 12,
            "scan_max_pages": 13,
            "page_limit": 14,
        },
        "cleanup_orphaned_media": {
            "enabled": True,
            "interval_seconds": 101,
            "startup_delay_seconds": 13,
            "timeout_seconds": 14,
            "candidate_page_limit": 15,
            "claim_batch_limit": 16,
            "claim_retry_seconds": 17,
            "orphaned_warning_threshold": 18,
        },
        "cleanup_expired_temporary_assets": {
            "enabled": False,
            "interval_seconds": 111,
            "startup_delay_seconds": 15,
            "timeout_seconds": 16,
            "batch_size": 17,
        },
        "cleanup_expired_browser_check_users": {
            "enabled": True,
            "interval_seconds": 116,
            "startup_delay_seconds": 16,
            "timeout_seconds": 17,
            "batch_size": 18,
        },
        "cleanup_expired_runtime_records": {
            "enabled": True,
            "interval_seconds": 131,
            "startup_delay_seconds": 31,
            "timeout_seconds": 32,
            "batch_limit": 33,
            "device_info_retention_days": 34,
            "model_lease_retention_days": 35,
            "auth_session_retention_days": 36,
        },
        "model_lease_scheduler": {
            "enabled": True,
            "interval_seconds": 121,
            "startup_delay_seconds": 17,
            "timeout_seconds": 18,
        },
    }


@pytest.mark.parametrize(
    ("database_url", "expected_host", "expected_port", "expected_database"),
    [
        (
            "postgresql+asyncpg://filomesa:password@localhost:5432/filomesa",
            "localhost",
            5432,
            "filomesa",
        ),
        (
            "postgresql+asyncpg://filomesa:p%40ssword@localhost:5432/filomesa",
            "localhost",
            5432,
            "filomesa",
        ),
        (
            "postgresql+asyncpg:///filomesa?host=/var/run/postgresql",
            None,
            None,
            "filomesa",
        ),
    ],
)
def test_build_database_settings_response_never_exposes_credentials(
    database_url: str,
    expected_host: str | None,
    expected_port: int | None,
    expected_database: str | None,
) -> None:
    response = response_builders.build_database_settings_response(database_url)

    assert response.host == expected_host
    assert response.port == expected_port
    assert response.database == expected_database
    dumped = response.model_dump()
    assert "url" not in dumped
    assert "username" not in dumped
    assert "password" not in dumped
    assert "password" not in repr(response)


def test_get_admin_settings_update_lock_reuses_state_lock() -> None:
    state = State()

    first = response_builders.get_admin_settings_update_lock(state)
    second = response_builders.get_admin_settings_update_lock(state)

    assert first is second
    assert state.admin_settings_update_lock is first


def test_get_admin_settings_update_lock_rejects_invalid_state_value() -> None:
    state = State()
    invalid_lock = object()
    state.admin_settings_update_lock = invalid_lock

    with pytest.raises(AppException) as exc_info:
        response_builders.get_admin_settings_update_lock(state)

    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR
    assert state.admin_settings_update_lock is invalid_lock


def test_build_system_settings_response_reports_media_apply_state_by_display_group() -> None:
    config = _create_sample_config().model_copy(
        update={
            "media": MediaSettings(
                client_image_resize_max_side_px=1024,
                client_image_resize_max_bytes=1_000_000,
                client_image_resize_avif_quality_ratio=0.7,
                small_image_quality=99,
                small_image_quality_threshold_bytes=200_000,
                message_text_max_bytes=90_000,
            )
        }
    )
    settings = _create_sample_settings()

    response = response_builders.build_system_settings_response(config, settings)

    assert response.media.small_image_quality == 99
    assert response.media.small_image_quality_threshold_bytes == 200_000
    assert response.media.active_small_image_quality == settings.media.small_image_quality
    assert response.media.client_image_resize_apply_state == SettingApplyState.APPLIED
    assert response.media.client_image_resize_strategy_apply_state == SettingApplyState.PENDING_RESTART
    assert response.media.small_image_quality_apply_state == SettingApplyState.PENDING_RESTART
    assert response.media.message_text_apply_state == SettingApplyState.PENDING_RESTART


def test_build_media_settings_response_maps_configured_active_and_apply_state_fields() -> None:
    configured_media = MediaSettings(
        client_image_resize_max_side_px=1111,
        client_image_resize_max_bytes=1_111_000,
        client_image_resize_avif_quality_ratio=0.61,
        small_image_quality_threshold_bytes=111_000,
        small_image_quality=91,
        message_text_max_bytes=22_000,
    )
    active_media = MediaSettings(
        client_image_resize_max_side_px=2222,
        client_image_resize_max_bytes=2_222_000,
        client_image_resize_avif_quality_ratio=0.72,
        small_image_quality_threshold_bytes=222_000,
        small_image_quality=92,
        message_text_max_bytes=44_000,
    )
    config = _create_sample_config().model_copy(update={"media": configured_media})
    settings = _create_sample_settings().model_copy(update={"media": active_media})

    response = response_builders.build_media_settings_response(config, settings)

    assert response.model_dump() == {
        "client_image_resize_policy": configured_media.client_image_resize_policy,
        "active_client_image_resize_policy": active_media.client_image_resize_policy,
        "client_image_resize_apply_state": SettingApplyState.APPLIED,
        "client_image_resize_max_side_px": 1111,
        "active_client_image_resize_max_side_px": 2222,
        "client_image_resize_max_bytes": 1_111_000,
        "active_client_image_resize_max_bytes": 2_222_000,
        "client_image_resize_avif_quality_ratio": 0.61,
        "active_client_image_resize_avif_quality_ratio": 0.72,
        "client_image_resize_strategy_apply_state": SettingApplyState.PENDING_RESTART,
        "small_image_quality_threshold_bytes": 111_000,
        "active_small_image_quality_threshold_bytes": 222_000,
        "small_image_quality": 91,
        "active_small_image_quality": 92,
        "small_image_quality_apply_state": SettingApplyState.PENDING_RESTART,
        "message_text_max_bytes": 22_000,
        "active_message_text_max_bytes": 44_000,
        "message_text_apply_state": SettingApplyState.PENDING_RESTART,
    }
