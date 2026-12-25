"""Integration coverage for database-owned maintenance execution settings."""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from filomesa.domain.value_objects.maintenance import MaintenanceJobContext, MaintenanceJobStatus
from filomesa.infrastructure.database.config_models import SystemConfig
from filomesa.presentation.constants import AuthHeaderName
from filomesa.presentation.server_factory import create_app_factory
from filomesa.usecase.maintenance import CleanupOldSessionsJob
from tests.auth_cookie_names import INSECURE_CSRF_COOKIE as CSRF_COOKIE
from tests.factories import make_http_test_client
from tests.integration.test_login_settings_composition import _create_login_user
from tests.settings_factory import TEST_RUNTIME_WRITE_TOKEN

_UPDATED_MAINTENANCE = {
    "cleanup_old_sessions": {"batch_limit": 37, "retention_days": 9},
    "cleanup_expired_pending_media": {
        "pending_retention_seconds": 901,
        "page_limit": 38,
        "expired_pending_warning_threshold": 39,
    },
    "scan_media_integrity": {"scan_max_pages": 40, "page_limit": 41},
    "cleanup_orphaned_media": {
        "candidate_page_limit": 42,
        "claim_batch_limit": 43,
        "claim_retry_seconds": 901,
        "orphaned_warning_threshold": 44,
    },
    "cleanup_expired_temporary_assets": {"batch_size": 45},
    "cleanup_expired_browser_check_users": {"batch_size": 46},
    "cleanup_expired_runtime_records": {
        "batch_limit": 47,
        "device_info_retention_days": 48,
        "model_lease_retention_days": 49,
        "auth_session_retention_days": 50,
    },
}


class _RecordingRetentionQuery:
    def __init__(self) -> None:
        self.calls: list[tuple[datetime, int]] = []

    async def list_sessions_older_than(self, *, older_than: datetime, limit: int) -> list[Any]:
        self.calls.append((older_than, limit))
        return []


class _RecordingUow:
    def __init__(self, retention_query: _RecordingRetentionQuery) -> None:
        self.chat_session_retention_query = retention_query

    async def __aenter__(self) -> _RecordingUow:
        return self

    async def __aexit__(self, exc_type: object, exc: object, traceback: object) -> None:
        return None


async def _read_persisted_maintenance(database_url: str) -> dict[str, Any]:
    engine = create_async_engine(database_url)
    try:
        async with AsyncSession(engine) as session:
            row = (await session.execute(select(SystemConfig))).scalar_one()
            return json.loads(row.config_json)["maintenance"]
    finally:
        await engine.dispose()


@pytest.mark.integration
def test_admin_maintenance_update_reaches_persistence_runtime_and_next_job_run(
    isolated_database_url: str,
    isolated_runtime_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The real admin route applies persisted execution values to the next job run."""
    admin_username, admin_password = asyncio.run(_create_login_user(isolated_database_url))
    monkeypatch.setenv("FILOMESA_DATABASE_URL", isolated_runtime_database_url)
    monkeypatch.setenv("FILOMESA_AUTH__COOKIE_SECURE", "false")
    monkeypatch.setenv("FILOMESA_AUTH__REFRESH_TOKEN_HASH_PEPPER", "test-refresh-pepper-000000000000")
    monkeypatch.setenv("FILOMESA_AUTH__AUTH_SESSION_TOKEN_HASH_PEPPER", "test-session-pepper-000000000000")
    monkeypatch.setenv("FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN", TEST_RUNTIME_WRITE_TOKEN)
    monkeypatch.delenv("FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN_FILE", raising=False)
    monkeypatch.setenv("FILOMESA_MAINTENANCE__ENABLED", "true")
    monkeypatch.setenv("FILOMESA_WORKFLOW_PRESETS_DIR", "examples/workflow")

    app = create_app_factory()

    with (
        patch(
            "filomesa.infrastructure.storage.s3.S3StorageService.check_health",
            new=AsyncMock(return_value=True),
        ),
        make_http_test_client(app, base_url="http://testserver", same_origin=True) as client,
    ):
        scheduler = app.state.maintenance_scheduler
        job, _ = scheduler._jobs["cleanup_old_sessions"]
        assert isinstance(job, CleanupOldSessionsJob)

        assert client.get("/auth/csrf").status_code == 200
        assert (
            client.post(
                "/auth/login",
                data={"username": admin_username, "password": admin_password},
            ).status_code
            == 200
        )
        csrf_token = client.cookies[CSRF_COOKIE]
        headers = {str(AuthHeaderName.CSRF_TOKEN): csrf_token}

        response = client.put("/api/admin/settings/maintenance", json=_UPDATED_MAINTENANCE, headers=headers)

        assert response.status_code == 200
        assert response.json()["maintenance"]["cleanup_old_sessions"]["batch_limit"] == 37
        assert app.state.settings.maintenance_execution.model_dump(mode="json") == _UPDATED_MAINTENANCE
        assert await_read_persisted_maintenance(isolated_runtime_database_url) == _UPDATED_MAINTENANCE

        updated_job, _ = scheduler._jobs["cleanup_old_sessions"]
        assert updated_job is job
        retention_query = _RecordingRetentionQuery()
        job._uow_factory = lambda: _RecordingUow(  # pyright: ignore[reportAttributeAccessIssue]  # replace the production UoW with a recording test double
            retention_query
        )

        started_at = datetime(2026, 1, 1, tzinfo=UTC)
        result = asyncio.run(
            job.run(
                MaintenanceJobContext(
                    started_at=started_at,
                    maintenance_run_token="integration-maintenance-run",
                )
            )
        )

        assert result.status is MaintenanceJobStatus.SUCCESS
        assert retention_query.calls == [(started_at - timedelta(days=9), 37)]


def await_read_persisted_maintenance(database_url: str) -> dict[str, Any]:
    """Run the async raw database read from this synchronous integration test."""
    return asyncio.run(_read_persisted_maintenance(database_url))
