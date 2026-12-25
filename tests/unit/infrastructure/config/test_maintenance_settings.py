"""Tests for maintenance settings."""

import pytest
from pydantic import ValidationError

from filomesa.domain.value_objects.maintenance_settings import MaintenanceExecutionSettings
from filomesa.domain.value_objects.model_lease import MODEL_LEASE_PROVIDER_KEEP_ALIVE_CADENCE
from filomesa.infrastructure.config.environment_models import EnvironmentMaintenanceSettings
from filomesa.infrastructure.config.maintenance import CleanupOrphanedMediaJobSettings, MaintenanceSettings
from filomesa.infrastructure.config.settings import CleanupOldSessionsJobSettings
from tests.settings_factory import make_test_settings


def _clear_maintenance_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("FILOMESA_MAINTENANCE__ENABLED", raising=False)
    monkeypatch.delenv("FILOMESA_MAINTENANCE__SHUTDOWN_GRACE_SECONDS", raising=False)
    monkeypatch.delenv("FILOMESA_MAINTENANCE__CLEANUP_OLD_SESSIONS__ENABLED", raising=False)
    monkeypatch.delenv("FILOMESA_MAINTENANCE__CLEANUP_OLD_SESSIONS__INTERVAL_SECONDS", raising=False)
    monkeypatch.delenv("FILOMESA_MAINTENANCE__CLEANUP_OLD_SESSIONS__STARTUP_DELAY_SECONDS", raising=False)
    monkeypatch.delenv("FILOMESA_MAINTENANCE__CLEANUP_OLD_SESSIONS__TIMEOUT_SECONDS", raising=False)
    monkeypatch.delenv("FILOMESA_MAINTENANCE__CLEANUP_OLD_SESSIONS__BATCH_LIMIT", raising=False)
    monkeypatch.delenv("FILOMESA_MAINTENANCE__CLEANUP_OLD_SESSIONS__RETENTION_DAYS", raising=False)


def test_maintenance_settings_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    """Maintenance settings use conservative defaults."""
    _clear_maintenance_env(monkeypatch)

    settings = EnvironmentMaintenanceSettings()

    assert settings.enabled is True
    assert settings.shutdown_grace_seconds == 10
    assert settings.cleanup_old_sessions.enabled is False
    assert settings.cleanup_old_sessions.interval_seconds == 3600
    assert settings.cleanup_old_sessions.startup_delay_seconds == 60
    assert settings.cleanup_old_sessions.timeout_seconds == 300
    assert not hasattr(settings.cleanup_old_sessions, "batch_limit")
    assert not hasattr(settings.cleanup_old_sessions, "retention_days")


def test_environment_maintenance_rejects_stale_window_at_heartbeat_boundary() -> None:
    with pytest.raises(ValidationError, match="export job stale window"):
        EnvironmentMaintenanceSettings(
            export_job_heartbeat_interval_seconds=30,
            export_job_stale_after_seconds=90,
        )


def test_composed_maintenance_rejects_stale_window_at_shutdown_boundary() -> None:
    payload = make_test_settings().maintenance.model_dump()
    payload["shutdown_grace_seconds"] = 120
    payload["export_job_stale_after_seconds"] = 120

    with pytest.raises(ValidationError, match="export job stale window"):
        MaintenanceSettings.model_validate(payload)


def test_cleanup_orphaned_media_settings_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    """Orphaned media asset cleanup uses a short poll cadence with a retry window longer than its timeout."""
    _clear_maintenance_env(monkeypatch)

    settings = EnvironmentMaintenanceSettings()

    orphan = settings.cleanup_orphaned_media
    assert orphan.enabled is True
    assert orphan.interval_seconds == 10 * 60
    assert orphan.timeout_seconds == 5 * 60
    assert orphan.startup_delay_seconds == 10 * 60


def test_model_lease_scheduler_interval_defaults_to_domain_cadence_contract(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The scheduler's default cadence must be derived from the model-lease domain contract, not a duplicate literal."""
    _clear_maintenance_env(monkeypatch)

    settings = EnvironmentMaintenanceSettings()

    assert settings.model_lease_scheduler.interval_seconds == int(
        MODEL_LEASE_PROVIDER_KEEP_ALIVE_CADENCE.total_seconds()
    )


def test_maintenance_settings_env_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    """Only scheduler fields remain in environment-owned maintenance settings."""
    monkeypatch.setenv("FILOMESA_MAINTENANCE__ENABLED", "false")
    monkeypatch.setenv("FILOMESA_MAINTENANCE__SHUTDOWN_GRACE_SECONDS", "25")
    monkeypatch.setenv("FILOMESA_MAINTENANCE__CLEANUP_OLD_SESSIONS__ENABLED", "true")
    monkeypatch.setenv("FILOMESA_MAINTENANCE__CLEANUP_OLD_SESSIONS__INTERVAL_SECONDS", "120")
    monkeypatch.setenv("FILOMESA_MAINTENANCE__CLEANUP_OLD_SESSIONS__STARTUP_DELAY_SECONDS", "5")
    monkeypatch.setenv("FILOMESA_MAINTENANCE__CLEANUP_OLD_SESSIONS__TIMEOUT_SECONDS", "30")
    settings = EnvironmentMaintenanceSettings.model_validate(
        {
            "cleanup_old_sessions": {
                "enabled": True,
                "interval_seconds": 120,
                "startup_delay_seconds": 5,
                "timeout_seconds": 30,
                "batch_limit": 7,
                "retention_days": 90,
            }
        }
    )

    assert settings.enabled is True
    assert settings.shutdown_grace_seconds == 10
    assert settings.cleanup_old_sessions.enabled is True
    assert settings.cleanup_old_sessions.interval_seconds == 120
    assert settings.cleanup_old_sessions.startup_delay_seconds == 5
    assert settings.cleanup_old_sessions.timeout_seconds == 30
    assert not hasattr(settings.cleanup_old_sessions, "batch_limit")
    assert not hasattr(settings.cleanup_old_sessions, "retention_days")


def test_maintenance_execution_settings_have_database_defaults() -> None:
    """Execution values use SystemConfig defaults instead of legacy environment inputs."""
    settings = MaintenanceExecutionSettings()

    assert settings.cleanup_old_sessions.batch_limit == 100
    assert settings.cleanup_old_sessions.retention_days is None
    assert settings.cleanup_expired_pending_media.pending_retention_seconds == 24 * 3600
    assert settings.cleanup_expired_pending_media.page_limit == 100
    assert settings.scan_media_integrity.scan_max_pages is None
    assert settings.cleanup_orphaned_media.claim_batch_limit == 200
    assert settings.cleanup_expired_temporary_assets.batch_size == 200
    assert settings.cleanup_expired_browser_check_users.batch_size == 100
    assert settings.cleanup_expired_runtime_records.device_info_retention_days is None


def test_cleanup_old_sessions_job_settings_rejects_invalid_limits() -> None:
    """Cleanup job timing and batch settings must be positive where required."""
    with pytest.raises(ValidationError):
        CleanupOldSessionsJobSettings(
            enabled=False,
            interval_seconds=0,
            startup_delay_seconds=0,
            timeout_seconds=1,
            batch_limit=1,
            retention_days=None,
        )

    with pytest.raises(ValidationError):
        CleanupOldSessionsJobSettings(
            enabled=False,
            interval_seconds=1,
            startup_delay_seconds=0,
            timeout_seconds=0,
            batch_limit=1,
            retention_days=None,
        )

    with pytest.raises(ValidationError):
        CleanupOldSessionsJobSettings(
            enabled=False,
            interval_seconds=1,
            startup_delay_seconds=0,
            timeout_seconds=1,
            batch_limit=0,
            retention_days=None,
        )

    with pytest.raises(ValidationError):
        CleanupOldSessionsJobSettings(
            enabled=False,
            interval_seconds=1,
            startup_delay_seconds=0,
            timeout_seconds=1,
            batch_limit=1,
            retention_days=0,
        )


def _orphaned_media_settings(*, timeout_seconds: int, claim_retry_seconds: int) -> CleanupOrphanedMediaJobSettings:
    return CleanupOrphanedMediaJobSettings(
        enabled=True,
        interval_seconds=600,
        startup_delay_seconds=0,
        timeout_seconds=timeout_seconds,
        candidate_page_limit=100,
        claim_batch_limit=200,
        claim_retry_seconds=claim_retry_seconds,
        orphaned_warning_threshold=10,
    )


def test_cleanup_orphaned_media_job_settings_requires_claim_retry_greater_than_timeout() -> None:
    """A stale-claim retry window that does not outlive the job timeout is rejected."""
    with pytest.raises(ValidationError, match="claim_retry_seconds must be greater than timeout_seconds"):
        _orphaned_media_settings(timeout_seconds=300, claim_retry_seconds=300)

    with pytest.raises(ValidationError, match="claim_retry_seconds must be greater than timeout_seconds"):
        _orphaned_media_settings(timeout_seconds=300, claim_retry_seconds=100)


def test_cleanup_orphaned_media_job_settings_accepts_retry_greater_than_timeout() -> None:
    """A retry window strictly longer than the job timeout is a valid configuration."""
    settings = _orphaned_media_settings(timeout_seconds=300, claim_retry_seconds=301)
    assert settings.claim_retry_seconds > settings.timeout_seconds
