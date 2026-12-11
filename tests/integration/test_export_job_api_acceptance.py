"""Fail-first HTTP acceptance coverage for asynchronous chat exports."""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from filomesa.domain.value_objects.durable_runtime_contract import (
    RUNTIME_CONTRACT_VERSION_HEADER,
)
from filomesa.presentation.constants import AuthHeaderName
from filomesa.presentation.server_factory import create_app_factory
from tests.auth_cookie_names import INSECURE_CSRF_COOKIE as CSRF_COOKIE
from tests.factories import make_http_test_client
from tests.integration.test_login_settings_composition import _create_login_user
from tests.settings_factory import TEST_RUNTIME_WRITE_TOKEN


def _configure_runtime_app(monkeypatch: pytest.MonkeyPatch, database_url: str) -> None:
    monkeypatch.setenv("FILOMESA_DATABASE_URL", database_url)
    monkeypatch.setenv("FILOMESA_AUTH__COOKIE_SECURE", "false")
    monkeypatch.setenv("FILOMESA_AUTH__REFRESH_TOKEN_HASH_PEPPER", "test-refresh-token-pepper-00000000")
    monkeypatch.setenv("FILOMESA_AUTH__AUTH_SESSION_TOKEN_HASH_PEPPER", "test-auth-session-token-pepper-000000")
    monkeypatch.setenv("FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN", TEST_RUNTIME_WRITE_TOKEN)
    monkeypatch.delenv("FILOMESA_RUNTIME_WRITE__EPOCH_TOKEN_FILE", raising=False)
    monkeypatch.setenv("FILOMESA_MAINTENANCE__ENABLED", "false")
    monkeypatch.setenv("FILOMESA_WORKFLOW_PRESETS_DIR", "examples/workflow")


@pytest.mark.integration
def test_export_job_can_be_started_and_observed_through_a_separate_request(
    isolated_database_url: str,
    isolated_runtime_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The public job ID and state are usable by a later authenticated request."""
    username, password = asyncio.run(_create_login_user(isolated_database_url))
    _configure_runtime_app(monkeypatch, isolated_runtime_database_url)
    app = create_app_factory()

    with (
        patch(
            "filomesa.infrastructure.storage.s3.S3StorageService.check_health",
            new=AsyncMock(return_value=True),
        ),
        patch("filomesa.presentation.export_job_runner.ExportJobRunner.submit_export"),
        patch("filomesa.infrastructure.storage.s3.S3StorageService.put", new=AsyncMock()),
        make_http_test_client(app, base_url="http://testserver", same_origin=True) as client,
    ):
        assert client.get("/auth/csrf").status_code == 200
        assert client.post("/auth/login", data={"username": username, "password": password}).status_code == 200
        csrf_token = client.cookies[CSRF_COOKIE]
        headers = {
            str(AuthHeaderName.CSRF_TOKEN): csrf_token,
            RUNTIME_CONTRACT_VERSION_HEADER: "1",
        }

        created = client.post("/api/exports", headers=headers)

        assert created.status_code == 202, created.text
        created_body = created.json()
        job_id = uuid.UUID(created_body["job_id"])
        assert created_body == {
            "job_id": str(job_id),
            "status": "pending",
            "created_at": created_body["created_at"],
        }

        async def read_settings_snapshot(snapshot_job_id: uuid.UUID) -> tuple[int, int, datetime | None]:
            engine = create_async_engine(isolated_database_url, echo=False)
            try:
                async with engine.connect() as connection:
                    result = await connection.execute(
                        text(
                            "SELECT retention_seconds, archive_size_limit_bytes, expires_at "
                            "FROM export_jobs WHERE id = :job_id"
                        ),
                        {"job_id": snapshot_job_id},
                    )
                    row = result.one()
                    return row.retention_seconds, row.archive_size_limit_bytes, row.expires_at
            finally:
                await engine.dispose()

        assert asyncio.run(read_settings_snapshot(job_id)) == (86400, 2147483648, None)

        updated_settings = client.put(
            "/api/admin/settings/export",
            headers={str(AuthHeaderName.CSRF_TOKEN): csrf_token},
            json={
                "zip_max_sessions": 100,
                "zip_max_media_total_bytes": 1_000_000,
                "zip_import_max_archive_bytes": 1_000_000,
                "zip_import_max_uncompressed_bytes": 1_000_000,
                "zip_import_max_members": 10,
                "export_job_retention_seconds": 259200,
                "export_job_max_archive_bytes": 3221225472,
            },
        )
        assert updated_settings.status_code == 200, updated_settings.text

        async def release_active_job() -> None:
            engine = create_async_engine(isolated_database_url, echo=False)
            try:
                async with engine.begin() as connection:
                    await connection.execute(
                        text(
                            "UPDATE export_jobs SET status = 'failed', completed_at = CURRENT_TIMESTAMP, "
                            "expires_at = CURRENT_TIMESTAMP + INTERVAL '1 day', error = 'processing_failed' "
                            "WHERE id = :job_id"
                        ),
                        {"job_id": job_id},
                    )
            finally:
                await engine.dispose()

        asyncio.run(release_active_job())
        second_created = client.post("/api/exports", headers=headers)
        assert second_created.status_code == 202, second_created.text
        second_job_id = uuid.UUID(second_created.json()["job_id"])
        first_snapshot = asyncio.run(read_settings_snapshot(job_id))
        assert first_snapshot[:2] == (86400, 2147483648)
        assert first_snapshot[2] is not None
        assert asyncio.run(read_settings_snapshot(second_job_id)) == (259200, 3221225472, None)

        storage_key = f"exports/{job_id}.zip"
        archive_bytes = bytes.fromhex("504b0506000000000000000000000000000000000000")
        completed_at = datetime.now(UTC)

        async def mark_job_completed() -> None:
            engine = create_async_engine(isolated_database_url, echo=False)
            try:
                async with engine.begin() as connection:
                    result = await connection.execute(
                        text(
                            """
                            UPDATE export_jobs
                            SET status = 'done', completed_at = :completed_at, error = NULL,
                                storage_key = :storage_key, expires_at = :expires_at
                            WHERE id = :job_id
                            """
                        ),
                        {
                            "completed_at": completed_at,
                            "storage_key": storage_key,
                            "expires_at": completed_at + timedelta(seconds=86400),
                            "job_id": job_id,
                        },
                    )
                    assert result.rowcount == 1
            finally:
                await engine.dispose()

        asyncio.run(mark_job_completed())
        assert asyncio.run(read_settings_snapshot(job_id)) == (
            86400,
            2147483648,
            completed_at + timedelta(seconds=86400),
        )

        observed = client.get(f"/api/exports/{job_id}", headers={RUNTIME_CONTRACT_VERSION_HEADER: "1"})

        assert observed.status_code == 200
        observed_body = observed.json()
        assert observed_body["job_id"] == str(job_id)
        assert observed_body["status"] == "done"
        assert observed_body["completed_at"] is not None
        assert observed_body["expires_at"] is not None
        assert observed_body["error"] is None
        assert set(observed_body) == {
            "job_id",
            "status",
            "created_at",
            "completed_at",
            "expires_at",
            "error",
        }

        with patch(
            "filomesa.infrastructure.storage.s3.S3StorageService.get",
            new=AsyncMock(return_value=archive_bytes),
        ) as get_archive:
            downloaded = client.get(f"/api/exports/{job_id}/download")

        assert downloaded.status_code == 200
        assert downloaded.headers["content-type"] == "application/zip"
        assert downloaded.headers["content-disposition"] == (f'attachment; filename="export-all-{job_id}.zip"')
        assert downloaded.content == archive_bytes
        get_archive.assert_awaited_once()


@pytest.mark.integration
def test_export_job_ids_do_not_reveal_another_users_job(
    isolated_database_url: str,
    isolated_runtime_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Foreign and absent job IDs share the same not-found response."""
    owner_credentials = asyncio.run(_create_login_user(isolated_database_url))
    other_credentials = asyncio.run(_create_login_user(isolated_database_url))
    _configure_runtime_app(monkeypatch, isolated_runtime_database_url)

    with (
        patch(
            "filomesa.infrastructure.storage.s3.S3StorageService.check_health",
            new=AsyncMock(return_value=True),
        ),
        patch("filomesa.infrastructure.storage.s3.S3StorageService.put", new=AsyncMock()),
        make_http_test_client(create_app_factory(), base_url="http://testserver", same_origin=True) as owner_client,
    ):
        assert owner_client.get("/auth/csrf").status_code == 200
        assert (
            owner_client.post(
                "/auth/login", data={"username": owner_credentials[0], "password": owner_credentials[1]}
            ).status_code
            == 200
        )
        csrf_token = owner_client.cookies[CSRF_COOKIE]
        headers = {
            str(AuthHeaderName.CSRF_TOKEN): csrf_token,
            RUNTIME_CONTRACT_VERSION_HEADER: "1",
        }
        created = owner_client.post("/api/exports", headers=headers)
        assert created.status_code == 202, created.text
        foreign_job_id = created.json()["job_id"]

    with (
        patch(
            "filomesa.infrastructure.storage.s3.S3StorageService.check_health",
            new=AsyncMock(return_value=True),
        ),
        patch("filomesa.infrastructure.storage.s3.S3StorageService.put", new=AsyncMock()),
        make_http_test_client(create_app_factory(), base_url="http://testserver", same_origin=True) as other_client,
    ):
        assert other_client.get("/auth/csrf").status_code == 200
        assert (
            other_client.post(
                "/auth/login", data={"username": other_credentials[0], "password": other_credentials[1]}
            ).status_code
            == 200
        )

        runtime_headers = {RUNTIME_CONTRACT_VERSION_HEADER: "1"}
        foreign_status = other_client.get(f"/api/exports/{foreign_job_id}", headers=runtime_headers)
        missing_status = other_client.get(f"/api/exports/{uuid.uuid4()}", headers=runtime_headers)
        foreign_download = other_client.get(f"/api/exports/{foreign_job_id}/download")
        missing_download = other_client.get(f"/api/exports/{uuid.uuid4()}/download")

        assert foreign_status.status_code == missing_status.status_code == 404
        assert foreign_download.status_code == missing_download.status_code == 404
        for foreign, missing in (
            (foreign_status.json(), missing_status.json()),
            (foreign_download.json(), missing_download.json()),
        ):
            assert foreign["detail"] == missing["detail"]
            assert foreign["error_code"] == missing["error_code"]


@pytest.mark.integration
def test_export_job_history_cancel_and_terminal_delete_contract(
    isolated_database_url: str,
    isolated_runtime_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The history endpoint preserves cancellation state until terminal deletion."""
    username, password = asyncio.run(_create_login_user(isolated_database_url))
    _configure_runtime_app(monkeypatch, isolated_runtime_database_url)
    app = create_app_factory()

    with (
        patch("filomesa.presentation.export_job_runner.ExportJobRunner.submit_export"),
        patch("filomesa.infrastructure.storage.s3.S3StorageService.check_health", new=AsyncMock(return_value=True)),
        patch("filomesa.infrastructure.storage.s3.S3StorageService.delete", new=AsyncMock()) as delete_archive,
        make_http_test_client(app, base_url="http://testserver", same_origin=True) as client,
    ):
        assert client.get("/auth/csrf").status_code == 200
        assert client.post("/auth/login", data={"username": username, "password": password}).status_code == 200
        csrf_token = client.cookies[CSRF_COOKIE]
        headers = {
            str(AuthHeaderName.CSRF_TOKEN): csrf_token,
            RUNTIME_CONTRACT_VERSION_HEADER: "1",
        }

        created = client.post("/api/exports", headers=headers)
        assert created.status_code == 202, created.text
        job_id = created.json()["job_id"]

        duplicate = client.post("/api/exports", headers=headers)
        assert duplicate.status_code == 409, duplicate.text
        assert duplicate.json()["error_code"] == "error.chat.exportJobActiveConflict"

        listed = client.get("/api/exports?offset=0&limit=20", headers=headers)
        assert listed.status_code == 200, listed.text
        assert listed.json()["next_offset"] is None
        assert listed.json()["total_count"] == 1
        assert [item["status"] for item in listed.json()["items"]] == ["pending"]

        cancelled = client.post(f"/api/exports/{job_id}/cancel", headers=headers)
        assert cancelled.status_code == 202, cancelled.text
        assert cancelled.json()["status"] == "cancel_requested"
        repeated = client.post(f"/api/exports/{job_id}/cancel", headers=headers)
        assert repeated.status_code == 200, repeated.text
        assert repeated.json()["status"] == "cancel_requested"

        async def terminalize_cancelled_job() -> None:
            engine = create_async_engine(isolated_database_url, echo=False)
            try:
                async with engine.begin() as connection:
                    await connection.execute(
                        text(
                            "UPDATE export_jobs SET status = 'cancelled', heartbeat_at = NULL, "
                            "completed_at = CURRENT_TIMESTAMP, expires_at = CURRENT_TIMESTAMP + INTERVAL '1 day', "
                            "error = NULL, storage_key = NULL WHERE id = :job_id"
                        ),
                        {"job_id": uuid.UUID(job_id)},
                    )
            finally:
                await engine.dispose()

        asyncio.run(terminalize_cancelled_job())
        terminal_list = client.get("/api/exports", headers=headers)
        assert terminal_list.status_code == 200, terminal_list.text
        assert [item["status"] for item in terminal_list.json()["items"]] == ["cancelled"]

        deleted = client.delete(f"/api/exports/{job_id}", headers=headers)
        assert deleted.status_code == 204, deleted.text
        delete_archive.assert_awaited_once()
        assert client.get("/api/exports", headers=headers).json() == {
            "items": [],
            "next_offset": None,
            "total_count": 0,
        }


@pytest.mark.integration
def test_export_job_status_lazily_reconciles_only_stale_active_jobs(
    isolated_database_url: str,
    isolated_runtime_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Terminal history remains readable while the single fresh active job stays pending."""
    username, password = asyncio.run(_create_login_user(isolated_database_url))
    _configure_runtime_app(monkeypatch, isolated_runtime_database_url)
    app = create_app_factory()
    runtime_headers = {RUNTIME_CONTRACT_VERSION_HEADER: "1"}

    with (
        patch("filomesa.presentation.export_job_runner.ExportJobRunner.submit_export"),
        patch("filomesa.infrastructure.storage.s3.S3StorageService.check_health", new=AsyncMock(return_value=True)),
        make_http_test_client(app, base_url="http://testserver", same_origin=True) as client,
    ):
        assert client.get("/auth/csrf").status_code == 200
        assert client.post("/auth/login", data={"username": username, "password": password}).status_code == 200
        csrf_token = client.cookies[CSRF_COOKIE]
        write_headers = {
            str(AuthHeaderName.CSRF_TOKEN): csrf_token,
            RUNTIME_CONTRACT_VERSION_HEADER: "1",
        }
        job_ids: list[str] = []
        for index in range(3):
            created = client.post("/api/exports", headers=write_headers)
            assert created.status_code == 202, created.text
            job_ids.append(created.json()["job_id"])
            if index < 2:
                engine = create_async_engine(isolated_database_url, echo=False)
                try:

                    async def release_job(engine: AsyncEngine = engine) -> None:
                        async with engine.begin() as connection:
                            await connection.execute(
                                text(
                                    "UPDATE export_jobs SET status = 'failed', completed_at = CURRENT_TIMESTAMP, "
                                    "expires_at = CURRENT_TIMESTAMP + INTERVAL '1 day', error = 'processing_failed' "
                                    "WHERE id = :job_id"
                                ),
                                {"job_id": uuid.UUID(job_ids[-1])},
                            )

                    asyncio.run(release_job())
                finally:
                    asyncio.run(engine.dispose())
        statuses = [client.get(f"/api/exports/{job_id}", headers=runtime_headers).json() for job_id in job_ids]

        assert [(item["status"], item["error"]) for item in statuses] == [
            ("failed", "processing_failed"),
            ("failed", "processing_failed"),
            ("pending", None),
        ]
