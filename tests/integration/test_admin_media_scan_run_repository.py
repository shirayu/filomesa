"""Integration tests for admin media scan run repository."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.repositories.admin_media_scan_run_repository import (
    AdminMediaScanRunCreate,
    AdminMediaScanRunListFilters,
    AdminMediaScanRunUpdate,
)
from filomesa.infrastructure.database.repositories.admin_media_scan_run import AdminMediaScanRunRepositoryImpl
from filomesa.usecase.media.admin_media_models import AdminMediaScanRunStatus


@pytest.mark.asyncio
async def test_scan_run_repository_create_update_list_and_get(db_session: AsyncSession) -> None:
    repository = AdminMediaScanRunRepositoryImpl(db_session)
    actor_user_id = uuid.uuid4()
    scan_run_id = uuid.uuid4()
    created_at = datetime.now(UTC) - timedelta(seconds=1)

    created = await repository.create_scan_run(
        AdminMediaScanRunCreate(
            scan_run_id=scan_run_id,
            actor_user_id=actor_user_id,
            status=AdminMediaScanRunStatus.RUNNING,
            criteria={"limit": 1, "include_storage_orphans": True},
            started_at=created_at,
            created_at=created_at,
        )
    )
    await db_session.commit()

    assert created.scan_run_id == scan_run_id
    assert created.summary is None

    updated = await repository.update_scan_run(
        scan_run_id,
        AdminMediaScanRunUpdate(
            status=AdminMediaScanRunStatus.COMPLETED,
            summary={
                "scanned_count": 1,
                "orphaned_storage_count": 1,
                "missing_storage_count": 0,
                "pending_count": 0,
                "pages_scanned": 1,
                "truncated": False,
                "message": None,
            },
            completed_at=datetime.now(UTC),
        ),
    )
    await db_session.commit()

    assert updated is not None
    assert updated.summary == {
        "scanned_count": 1,
        "orphaned_storage_count": 1,
        "missing_storage_count": 0,
        "pending_count": 0,
        "pages_scanned": 1,
        "truncated": False,
        "message": None,
    }
    assert await repository.get_scan_run(scan_run_id) == updated

    listed = await repository.list_scan_runs(AdminMediaScanRunListFilters(limit=10))
    assert tuple(item.scan_run_id for item in listed.items) == (scan_run_id,)
    assert listed.next_cursor is None


@pytest.mark.asyncio
async def test_scan_run_repository_list_paginates_across_cursor_boundary(db_session: AsyncSession) -> None:
    repository = AdminMediaScanRunRepositoryImpl(db_session)
    actor_user_id = uuid.uuid4()
    now = datetime.now(UTC)

    newest_id = uuid.uuid4()
    middle_id = uuid.uuid4()
    oldest_id = uuid.uuid4()
    for scan_run_id, created_at in (
        (newest_id, now),
        (middle_id, now - timedelta(minutes=1)),
        (oldest_id, now - timedelta(minutes=2)),
    ):
        await repository.create_scan_run(
            AdminMediaScanRunCreate(
                scan_run_id=scan_run_id,
                actor_user_id=actor_user_id,
                status=AdminMediaScanRunStatus.RUNNING,
                criteria={"limit": 1},
                started_at=created_at,
                created_at=created_at,
            )
        )
    await db_session.commit()

    first_page = await repository.list_scan_runs(AdminMediaScanRunListFilters(limit=2))
    assert tuple(item.scan_run_id for item in first_page.items) == (newest_id, middle_id)
    assert first_page.next_cursor is not None

    second_page = await repository.list_scan_runs(AdminMediaScanRunListFilters(limit=2, cursor=first_page.next_cursor))
    assert tuple(item.scan_run_id for item in second_page.items) == (oldest_id,)
    assert second_page.next_cursor is None


@pytest.mark.asyncio
async def test_scan_run_repository_list_ignores_malformed_cursor(db_session: AsyncSession) -> None:
    repository = AdminMediaScanRunRepositoryImpl(db_session)
    actor_user_id = uuid.uuid4()
    scan_run_id = uuid.uuid4()
    created_at = datetime.now(UTC)

    await repository.create_scan_run(
        AdminMediaScanRunCreate(
            scan_run_id=scan_run_id,
            actor_user_id=actor_user_id,
            status=AdminMediaScanRunStatus.RUNNING,
            criteria={"limit": 1},
            started_at=created_at,
            created_at=created_at,
        )
    )
    await db_session.commit()

    listed = await repository.list_scan_runs(AdminMediaScanRunListFilters(limit=10, cursor="not-a-valid-cursor"))
    assert tuple(item.scan_run_id for item in listed.items) == (scan_run_id,)


@pytest.mark.asyncio
async def test_scan_run_repository_update_missing_run_returns_none(db_session: AsyncSession) -> None:
    repository = AdminMediaScanRunRepositoryImpl(db_session)

    result = await repository.update_scan_run(
        uuid.uuid4(),
        AdminMediaScanRunUpdate(
            status=AdminMediaScanRunStatus.COMPLETED,
            completed_at=datetime.now(UTC),
        ),
    )

    assert result is None
