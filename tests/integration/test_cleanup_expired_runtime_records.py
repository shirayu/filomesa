"""Real PostgreSQL coverage for expired and orphaned runtime record cleanup."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta

import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from filomesa.domain.entities.auth_session import AuthSession
from filomesa.domain.entities.refresh_session import RefreshSession
from filomesa.domain.value_objects.auth_session_device_info import AuthSessionDeviceInfo
from filomesa.domain.value_objects.auth_session_token import AuthSessionTokenHash
from filomesa.domain.value_objects.identifiers import RefreshTokenFamilyId
from filomesa.domain.value_objects.maintenance import MaintenanceJobContext, MaintenanceJobResult
from filomesa.domain.value_objects.maintenance_settings import MaintenanceExecutionSettings
from filomesa.domain.value_objects.refresh_token import RefreshTokenHash
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
from filomesa.usecase.maintenance.cleanup_expired_runtime_records import CleanupExpiredRuntimeRecordsJob


@pytest_asyncio.fixture
async def uow(isolated_database_url: str) -> AsyncIterator[SqlAlchemyUnitOfWork]:
    engine = create_async_engine(isolated_database_url)
    yield SqlAlchemyUnitOfWork(lambda: AsyncSession(engine))
    await engine.dispose()


async def _run(uow: SqlAlchemyUnitOfWork, execution: dict[str, int | None]) -> MaintenanceJobResult:
    job = CleanupExpiredRuntimeRecordsJob(
        uow_factory=lambda: uow,
        execution_settings_factory=lambda: MaintenanceExecutionSettings.model_validate(
            {"cleanup_expired_runtime_records": execution}
        ),
    )
    return await job.run(MaintenanceJobContext(started_at=datetime.now(UTC), maintenance_run_token="cleanup-test"))


async def _surviving_families(
    uow: SqlAlchemyUnitOfWork, families: list[RefreshTokenFamilyId]
) -> set[RefreshTokenFamilyId]:
    async with uow:
        records = await uow.auth_session_device_info.list_by_token_family_ids(families)
    return {record.token_family_id for record in records}


@pytest.mark.integration
@pytest.mark.asyncio
async def test_only_old_orphaned_device_labels_are_deleted(uow: SqlAlchemyUnitOfWork) -> None:
    now = datetime.now(UTC)
    old = now - timedelta(days=8)
    recent = now - timedelta(days=6)
    orphan_old, orphan_recent, with_refresh, with_auth = (uuid.uuid4() for _ in range(4))
    families = [orphan_old, orphan_recent, with_refresh, with_auth]
    async with uow:
        user = await uow.user.create_user(
            username="runtime-cleanup-user", email="runtime-cleanup@example.com", role=UserRole.USER
        )
        assert user.id is not None
        await uow.refresh_session.add(
            RefreshSession(
                id=uuid.uuid4(),
                user_id=user.id,
                token_hash=RefreshTokenHash.validate("a" * 64),
                token_family_id=with_refresh,
                expires_at=old,
                revoked_at=old,
            )
        )
        await uow.auth_session.add(
            AuthSession(
                user_id=user.id,
                token_hash=AuthSessionTokenHash.validate("b" * 64),
                token_family_id=with_auth,
                expires_at=old,
            )
        )
        for family, created_at in zip(families, [old, recent, old, old], strict=True):
            await uow.auth_session_device_info.add(
                AuthSessionDeviceInfo(token_family_id=family, device_label="label", created_at=created_at)
            )
        await uow.commit()

    skipped = await _run(uow, {"device_info_retention_days": None})

    assert skipped.processed_count == 0
    assert await _surviving_families(uow, families) == set(families)

    result = await _run(uow, {"device_info_retention_days": 7})

    assert result.processed_count == 1
    assert await _surviving_families(uow, families) == {orphan_recent, with_refresh, with_auth}


@pytest.mark.integration
@pytest.mark.asyncio
async def test_batch_limit_deletes_the_oldest_orphans_first(uow: SqlAlchemyUnitOfWork) -> None:
    now = datetime.now(UTC)
    oldest, older, old = (uuid.uuid4() for _ in range(3))
    async with uow:
        for family, age_days in [(old, 3), (oldest, 5), (older, 4)]:
            await uow.auth_session_device_info.add(
                AuthSessionDeviceInfo(
                    token_family_id=family, device_label=None, created_at=now - timedelta(days=age_days)
                )
            )
        await uow.commit()

    result = await _run(uow, {"device_info_retention_days": 1, "batch_limit": 2})

    assert result.processed_count == 2
    assert await _surviving_families(uow, [oldest, older, old]) == {old}
