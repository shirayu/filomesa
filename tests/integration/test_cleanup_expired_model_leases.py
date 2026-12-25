"""Real PostgreSQL coverage for expired model lease cleanup."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest
import pytest_asyncio
from sqlalchemy import column, select, table, update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.maintenance import MaintenanceJobContext, MaintenanceJobResult
from filomesa.domain.value_objects.maintenance_settings import MaintenanceExecutionSettings
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.model_lease import ModelLease
from filomesa.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
from filomesa.usecase.maintenance.cleanup_expired_runtime_records import CleanupExpiredRuntimeRecordsJob
from tests.integration.model_lease_support import create_committed_user

_MODEL = ModelIdentifier.parse("llama-swap::cleanup-model")
_LEASES = table("model_leases", column("lease_id"), column("expires_at"))


@pytest_asyncio.fixture
async def engine(isolated_database_url: str) -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(isolated_database_url)
    yield engine
    await engine.dispose()


def _uow(engine: AsyncEngine) -> SqlAlchemyUnitOfWork:
    return SqlAlchemyUnitOfWork(lambda: AsyncSession(engine))


async def _run(engine: AsyncEngine, execution: dict[str, int | None]) -> MaintenanceJobResult:
    job = CleanupExpiredRuntimeRecordsJob(
        uow_factory=lambda: _uow(engine),
        execution_settings_factory=lambda: MaintenanceExecutionSettings.model_validate(
            {"cleanup_expired_runtime_records": execution}
        ),
    )
    return await job.run(MaintenanceJobContext(started_at=datetime.now(UTC), maintenance_run_token="lease-test"))


async def _acquire(engine: AsyncEngine, user_id: uuid.UUID, owner_id: uuid.UUID, command_id: uuid.UUID) -> ModelLease:
    async with _uow(engine) as uow:
        lease = await uow.model_lease_acquire.acquire(
            user_id=user_id, owner_id=owner_id, model_identifier=_MODEL, command_id=command_id
        )
        await uow.commit()
    return lease


async def _set_expiry(engine: AsyncEngine, lease: ModelLease, expires_at: datetime) -> None:
    async with AsyncSession(engine) as session:
        await session.execute(update(_LEASES).where(_LEASES.c.lease_id == lease.lease_id).values(expires_at=expires_at))
        await session.commit()


async def _lease_ids(engine: AsyncEngine) -> set[uuid.UUID]:
    async with AsyncSession(engine) as session:
        return set((await session.execute(select(_LEASES.c.lease_id))).scalars().all())


@pytest.mark.integration
@pytest.mark.asyncio
async def test_only_leases_expired_beyond_retention_are_deleted(
    engine: AsyncEngine, isolated_database_url: str
) -> None:
    user_id = await create_committed_user(isolated_database_url)
    old, recent, active = [await _acquire(engine, user_id, uuid.uuid4(), uuid.uuid4()) for _ in range(3)]
    now = datetime.now(UTC)
    await _set_expiry(engine, old, now - timedelta(days=8))
    await _set_expiry(engine, recent, now - timedelta(days=6))

    unset = await _run(engine, {"model_lease_retention_days": None})

    assert unset.processed_count == 0
    assert await _lease_ids(engine) == {old.lease_id, recent.lease_id, active.lease_id}

    result = await _run(engine, {"model_lease_retention_days": 7})

    assert result.processed_count == 1
    assert await _lease_ids(engine) == {recent.lease_id, active.lease_id}


@pytest.mark.integration
@pytest.mark.asyncio
async def test_retried_acquire_command_replays_the_same_result_after_cleanup(
    engine: AsyncEngine, isolated_database_url: str
) -> None:
    user_id = await create_committed_user(isolated_database_url)
    owner_id, command_id = uuid.uuid4(), uuid.uuid4()
    original = await _acquire(engine, user_id, owner_id, command_id)
    await _set_expiry(engine, original, datetime.now(UTC) - timedelta(days=8))

    assert (await _run(engine, {"model_lease_retention_days": 7})).processed_count == 1
    replay = await _acquire(engine, user_id, owner_id, command_id)

    assert replay == original
    assert await _lease_ids(engine) == set()

    async with _uow(engine) as uow:
        await uow.model_lease_release_all.release_all(
            user_id=user_id, model_identifier=_MODEL, expected_control_revision=original.control_revision
        )
        await uow.commit()
    with pytest.raises(AppException) as conflict:
        await _acquire(engine, user_id, owner_id, command_id)
    assert conflict.value.error_code == ServerErrorCode.MODEL_LEASE_CONTROL_REVISION_CONFLICT


@pytest.mark.integration
@pytest.mark.asyncio
async def test_lease_refreshed_by_a_concurrent_transaction_survives(
    engine: AsyncEngine, isolated_database_url: str
) -> None:
    user_id = await create_committed_user(isolated_database_url)
    lease = await _acquire(engine, user_id, uuid.uuid4(), uuid.uuid4())
    now = datetime.now(UTC)
    await _set_expiry(engine, lease, now - timedelta(days=8))

    async with AsyncSession(engine) as writer:
        await writer.execute(
            update(_LEASES).where(_LEASES.c.lease_id == lease.lease_id).values(expires_at=now + timedelta(minutes=5))
        )
        while_locked = await _run(engine, {"model_lease_retention_days": 7})
        await writer.commit()

    assert while_locked.processed_count == 0
    assert (await _run(engine, {"model_lease_retention_days": 7})).processed_count == 0
    assert await _lease_ids(engine) == {lease.lease_id}
