"""Fail-first acceptance coverage for durable export job state."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.export_job import ExportJobOutcomeCode, NewExportJob
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
from filomesa.usecase.export.cleanup_expired_archives import (
    CleanupExpiredExportArchivesUseCase,
    CleanupExpiredExportArchivesUseCaseRequest,
)
from tests.fakes.media_storage import FakeMediaStorage
from tests.integration.conftest import create_test_user


@pytest.mark.integration
@pytest.mark.asyncio
async def test_completed_export_job_is_visible_from_a_new_database_session(
    integration_database_url: str,
) -> None:
    """A committed completion and its private storage key survive the creating session."""
    engine = create_async_engine(integration_database_url, echo=False)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with session_factory() as writer:
            user_id = await create_test_user(writer)
            job_id = uuid.UUID("a761a02a-9389-4c5a-9569-0806088b73d1")
            completed_at = datetime(2030, 1, 2, 3, 4, 5, tzinfo=UTC)
            expires_at = completed_at + timedelta(seconds=86400)
            await writer.execute(
                text(
                    """
                    INSERT INTO export_jobs (
                        id, user_id, status, created_at, heartbeat_at, completed_at,
                        error, storage_key, expires_at, retention_seconds,
                        archive_size_limit_bytes
                    ) VALUES (
                        :id, :user_id, 'done', :created_at, NULL, :completed_at,
                        NULL, :storage_key, :expires_at, 86400, 2147483648
                    )
                    """
                ),
                {
                    "id": job_id,
                    "user_id": user_id,
                    "created_at": completed_at - timedelta(minutes=1),
                    "completed_at": completed_at,
                    "storage_key": f"exports/{job_id}.zip",
                    "expires_at": expires_at,
                },
            )
            await writer.commit()

        async with session_factory() as reader:
            row = (
                await reader.execute(
                    text(
                        """
                        SELECT status, storage_key, completed_at, expires_at
                        FROM export_jobs
                        WHERE id = :id AND user_id = :user_id
                        """
                    ),
                    {"id": job_id, "user_id": user_id},
                )
            ).one()

        assert row.status == "done"
        assert row.storage_key == f"exports/{job_id}.zip"
        assert row.completed_at == completed_at
        assert row.expires_at == expires_at
    finally:
        await engine.dispose()


@pytest.mark.integration
@pytest.mark.asyncio
async def test_expired_cancelled_export_job_is_removed_by_archive_cleanup(
    integration_database_url: str,
) -> None:
    """Expired cancelled jobs are part of terminal archive retention cleanup."""
    engine = create_async_engine(integration_database_url, echo=False)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    job_id = uuid.UUID("a761a02a-9389-4c5a-9569-0806088b73d2")
    try:
        async with session_factory() as writer:
            user_id = await create_test_user(writer)
            await writer.execute(
                text(
                    """
                    INSERT INTO export_jobs (
                        id, user_id, status, created_at, heartbeat_at, completed_at,
                        error, storage_key, expires_at, retention_seconds,
                        archive_size_limit_bytes
                    ) VALUES (
                        :id, :user_id, 'cancelled', CURRENT_TIMESTAMP, NULL, CURRENT_TIMESTAMP,
                        NULL, NULL, CURRENT_TIMESTAMP - INTERVAL '1 second', 86400, 2147483648
                    )
                    """
                ),
                {"id": job_id, "user_id": user_id},
            )
            await writer.commit()

        usecase = CleanupExpiredExportArchivesUseCase(
            uow_factory=lambda: SqlAlchemyUnitOfWork(lambda: AsyncSession(engine)),
            storage=FakeMediaStorage(),
        )
        result = await usecase.execute(CleanupExpiredExportArchivesUseCaseRequest(batch_size=10))

        assert result.candidate_count == 1
        assert result.deleted_count == 1
        assert result.error_count == 0
        async with engine.connect() as reader:
            remaining = await reader.scalar(text("SELECT count(*) FROM export_jobs WHERE id = :id"), {"id": job_id})
        assert remaining == 0
    finally:
        await engine.dispose()


@pytest.mark.integration
@pytest.mark.asyncio
async def test_export_job_status_rejects_values_outside_the_closed_contract(
    integration_database_url: str,
) -> None:
    """Persisted status values are limited to the independently fixed six-value contract."""
    engine = create_async_engine(integration_database_url, echo=False)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    try:
        async with session_factory() as session:
            table_exists = await session.scalar(text("SELECT to_regclass('export_jobs') IS NOT NULL"))
            assert table_exists is True
            user_id = await create_test_user(session)
            with pytest.raises(DBAPIError):
                await session.execute(
                    text(
                        """
                        INSERT INTO export_jobs (
                            id, user_id, status, created_at, retention_seconds,
                            archive_size_limit_bytes
                        ) VALUES (
                            :id, :user_id, 'expired', CURRENT_TIMESTAMP, 86400, 2147483648
                        )
                        """
                    ),
                    {"id": uuid.uuid4(), "user_id": user_id},
                )
    finally:
        await engine.dispose()


@pytest.mark.integration
@pytest.mark.asyncio
async def test_export_job_lifecycle_mutations_require_the_expected_persisted_state(
    integration_database_url: str,
) -> None:
    """Atomic job commands only transition records from the state each command owns."""
    engine = create_async_engine(integration_database_url, echo=False)
    job_ids = [uuid.uuid4() for _ in range(6)]
    user_ids: list[uuid.UUID] = []

    async def create_job(job_id: uuid.UUID, user_id: uuid.UUID) -> None:
        async with SqlAlchemyUnitOfWork(lambda: AsyncSession(engine)) as uow:
            await uow.export_job_creator.create_job(
                NewExportJob(
                    id=job_id,
                    user_id=user_id,
                    retention_seconds=86400,
                    archive_size_limit_bytes=2_147_483_648,
                )
            )
            await uow.commit()

    try:
        async with async_sessionmaker(engine, expire_on_commit=False)() as session:
            user_ids = [await create_test_user(session) for _ in job_ids]
            await session.commit()

        await create_job(job_ids[0], user_ids[0])
        with pytest.raises(AppException) as active_job_error:
            await create_job(uuid.uuid4(), user_ids[0])
        assert active_job_error.value.error_code == ChatErrorCode.EXPORT_JOB_ACTIVE_CONFLICT
        async with SqlAlchemyUnitOfWork(lambda: AsyncSession(engine)) as uow:
            assert await uow.export_job_lifecycle.claim_job(job_ids[0]) is True
            assert await uow.export_job_lifecycle.claim_job(job_ids[0]) is False
            assert await uow.export_job_lifecycle.heartbeat_job(job_ids[0]) is True
            assert (
                await uow.export_job_lifecycle.finish_job(
                    job_ids[0], error=None, storage_key=MediaObjectKey.parse(f"exports/{job_ids[0]}.zip")
                )
                is True
            )
            assert (
                await uow.export_job_lifecycle.fail_running_job(job_ids[0], ExportJobOutcomeCode.PROCESSING_FAILED)
                is False
            )
            assert await uow.export_job_deletion.delete_terminal_job(job_ids[0], user_ids[1]) is False
            assert await uow.export_job_deletion.delete_terminal_job(job_ids[0], user_ids[0]) is True
            await uow.commit()

        await create_job(job_ids[1], user_ids[1])
        async with SqlAlchemyUnitOfWork(lambda: AsyncSession(engine)) as uow:
            assert (
                await uow.export_job_creator.fail_pending_job(job_ids[1], ExportJobOutcomeCode.PROCESSING_FAILED)
                is True
            )
            assert (
                await uow.export_job_creator.fail_pending_job(job_ids[1], ExportJobOutcomeCode.PROCESSING_FAILED)
                is False
            )
            await uow.commit()

        await create_job(job_ids[2], user_ids[2])
        async with SqlAlchemyUnitOfWork(lambda: AsyncSession(engine)) as uow:
            assert await uow.export_job_cancellation.request_cancel(job_ids[2], user_ids[2]) is True
            assert await uow.export_job_cancellation.request_cancel(job_ids[2], user_ids[2]) is False
            assert await uow.export_job_lifecycle.finalize_cancelled_job(job_ids[2]) is True
            assert await uow.export_job_lifecycle.finalize_cancelled_job(job_ids[2]) is False
            await uow.commit()

        await create_job(job_ids[3], user_ids[3])
        async with SqlAlchemyUnitOfWork(lambda: AsyncSession(engine)) as uow:
            assert await uow.export_job_lifecycle.claim_job(job_ids[3]) is True
            assert (
                await uow.export_job_lifecycle.fail_running_job(job_ids[3], ExportJobOutcomeCode.PROCESSING_FAILED)
                is True
            )
            assert (
                await uow.export_job_lifecycle.fail_running_job(job_ids[3], ExportJobOutcomeCode.PROCESSING_FAILED)
                is False
            )
            await uow.commit()

        await create_job(job_ids[4], user_ids[4])
        await create_job(job_ids[5], user_ids[5])
        async with engine.begin() as connection:
            await connection.execute(
                text(
                    "UPDATE export_jobs SET created_at = CURRENT_TIMESTAMP - INTERVAL '1 hour' WHERE id = :pending_id"
                ),
                {"pending_id": job_ids[4]},
            )
            await connection.execute(
                text(
                    "UPDATE export_jobs SET status = 'running', heartbeat_at = CURRENT_TIMESTAMP - "
                    "INTERVAL '1 hour' WHERE id = :running_id"
                ),
                {"running_id": job_ids[5]},
            )

        async with SqlAlchemyUnitOfWork(lambda: AsyncSession(engine)) as uow:
            assert await uow.export_job_recovery.reconcile_stale_jobs(60) == 2
            await uow.commit()
    finally:
        await engine.dispose()


@pytest.mark.integration
def test_startup_reconciliation_fails_stale_pending_and_running_jobs(
    isolated_database_url: str,
    isolated_runtime_database_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Mandatory startup recovery uses DB time and leaves fresh and terminal records untouched."""
    import asyncio
    from datetime import UTC, datetime, timedelta

    from sqlalchemy import text
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    from filomesa.presentation.server_factory import create_app_factory
    from tests.factories import make_http_test_client
    from tests.integration.test_export_job_api_acceptance import _configure_runtime_app

    async def seed_jobs() -> tuple[uuid.UUID, list[uuid.UUID]]:
        engine = create_async_engine(isolated_database_url, echo=False)
        try:
            async with async_sessionmaker(engine, expire_on_commit=False)() as connection:
                user_ids = [await create_test_user(connection) for _ in range(3)]
                current = datetime.now(UTC)
                job_ids = [uuid.uuid4() for _ in range(4)]
                rows = (
                    (job_ids[0], user_ids[0], "pending", current - timedelta(minutes=10), None, None, None, None),
                    (job_ids[1], user_ids[1], "running", current, current - timedelta(minutes=10), None, None, None),
                    (job_ids[2], user_ids[2], "pending", current, None, None, None, None),
                    (
                        job_ids[3],
                        user_ids[0],
                        "failed",
                        current,
                        None,
                        current - timedelta(minutes=1),
                        current + timedelta(hours=1),
                        "processing_failed",
                    ),
                )
                for job_id, user_id, state, created_at, heartbeat_at, completed_at, expires_at, error in rows:
                    await connection.execute(
                        text(
                            "INSERT INTO export_jobs (id, user_id, status, created_at, heartbeat_at, completed_at, "
                            "error, expires_at, retention_seconds, archive_size_limit_bytes) VALUES "
                            "(:id, :user_id, :status, :created_at, :heartbeat_at, :completed_at, :error, :expires_at, "
                            "86400, 2147483648)"
                        ),
                        {
                            "id": job_id,
                            "user_id": user_id,
                            "status": state,
                            "created_at": created_at,
                            "heartbeat_at": heartbeat_at,
                            "completed_at": completed_at,
                            "error": error,
                            "expires_at": expires_at,
                        },
                    )
                await connection.commit()
            return user_ids[0], job_ids
        finally:
            await engine.dispose()

    _, job_ids = asyncio.run(seed_jobs())
    _configure_runtime_app(monkeypatch, isolated_runtime_database_url)

    with (
        patch("filomesa.infrastructure.storage.s3.S3StorageService.check_health", new=AsyncMock(return_value=True)),
        make_http_test_client(create_app_factory(), base_url="http://testserver") as client,
    ):
        assert client.get("/health").status_code == 200

    verify_engine = create_async_engine(isolated_database_url, echo=False)
    try:

        async def read_states() -> list[tuple[str, str | None]]:
            async with verify_engine.connect() as connection:
                result = await connection.execute(
                    text(
                        "SELECT status, error FROM export_jobs WHERE id IN ("
                        + ", ".join(f":id_{index}" for index in range(len(job_ids)))
                        + ")"
                    ),
                    {f"id_{index}": job_id for index, job_id in enumerate(job_ids)},
                )
                return [(row.status, row.error) for row in result]

        assert sorted(asyncio.run(read_states())) == sorted(
            [
                ("failed", "processing_failed"),
                ("failed", "processing_failed"),
                ("pending", None),
                ("failed", "processing_failed"),
            ]
        )
    finally:
        asyncio.run(verify_engine.dispose())
