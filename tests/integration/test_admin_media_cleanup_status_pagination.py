"""Integration test for the admin media cleanup_status scan-to-fill filter.

`AdminMediaUseCase.list_assets` computes `cleanup_status` server-side (it is
not a DB column), so a `cleanup_status` filter cannot be pushed into the
repository's SQL WHERE clause. Instead the use case scans underlying DB pages
(offset-paginated, see `filomesa/usecase/media/pagination_cursor.py`) until
either the requested `limit` of matching items is filled or the underlying
inventory is exhausted, and returns a `next_cursor` that points at the next
unconsumed underlying row so a follow-up call neither re-scans nor skips rows.

This is a real-DB test (not a stub unit test) because the scan loop issues
multiple sequential `list_admin_assets` SQL pages against ascending offsets,
and the goal is to independently verify no duplicate/missing assets across
those real paginated calls end-to-end through the use case.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from filomesa.domain.repositories.media_asset_cleanup_repository import AdminMediaCleanupStatus
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.media_asset import MediaPurpose
from filomesa.domain.value_objects.media_cleanup_policy import MediaCleanupMode, SystemMediaCleanupPolicy
from filomesa.domain.value_objects.system_config import SystemConfig
from filomesa.infrastructure.database.media_models import MediaAssetModel
from filomesa.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
from filomesa.usecase.media.admin_media import AdminMediaUseCase
from filomesa.usecase.media.admin_media_models import AdminMediaAssetListRequest
from tests.integration.conftest import create_test_user
from tests.integration.media_asset_cleanup_test_support import insert_media_asset


def _session_factory(database_url: str):
    engine = create_async_engine(database_url)

    def factory() -> AsyncSession:
        return AsyncSession(engine, expire_on_commit=False)

    return factory, engine


@pytest.mark.asyncio
async def test_cleanup_status_filter_scans_to_fill_across_underlying_pages_without_dup_or_gap(
    isolated_database_url: str,
) -> None:
    factory, engine = _session_factory(isolated_database_url)
    try:
        now = datetime.now(UTC)
        async with AsyncSession(engine, expire_on_commit=False) as seed_session:
            user_id = await create_test_user(seed_session)

            # IMMEDIATE system policy so every asset with unreferenced_since set
            # projects to ELIGIBLE, and every asset without it stays NOT_SCHEDULED.
            config_uow = SqlAlchemyUnitOfWork(lambda: seed_session)
            async with config_uow:
                await config_uow.system_config.upsert(
                    SystemConfig(media_cleanup_policy=SystemMediaCleanupPolicy(mode=MediaCleanupMode.IMMEDIATE))
                )
                await config_uow.commit()

            # First underlying page worth of non-matching (not_scheduled) assets,
            # created most-recently-first so CREATED_DESC sort keeps them first.
            not_scheduled_ids: list[uuid.UUID] = []
            for index in range(3):
                asset_id = await insert_media_asset(
                    seed_session,
                    user_id=user_id,
                    purpose=MediaPurpose.VISION,
                    filename=f"not-scheduled-{index}.jpg",
                    source_size=100,
                    created_at=now - timedelta(seconds=index),
                    variant_sizes=(50,),
                )
                not_scheduled_ids.append(asset_id)

            # Later underlying pages worth of matching (eligible) assets.
            eligible_ids: list[uuid.UUID] = []
            for index in range(5):
                asset_id = await insert_media_asset(
                    seed_session,
                    user_id=user_id,
                    purpose=MediaPurpose.VISION,
                    filename=f"eligible-{index}.jpg",
                    source_size=100,
                    created_at=now - timedelta(seconds=10 + index),
                    variant_sizes=(50,),
                )
                asset = await seed_session.get(MediaAssetModel, asset_id)
                assert asset is not None
                asset.unreferenced_since = now - timedelta(hours=1)
                seed_session.add(asset)
                eligible_ids.append(asset_id)
            await seed_session.commit()

        limit = 2
        uow = SqlAlchemyUnitOfWork(factory)
        usecase = AdminMediaUseCase(uow=uow, storage=AsyncMock(spec=MediaStorageInterface), claim_retry_seconds=900)

        first_page = await usecase.list_assets(
            AdminMediaAssetListRequest(
                owner_user_id=user_id,
                cleanup_status=AdminMediaCleanupStatus.ELIGIBLE,
                limit=limit,
            )
        )

        assert len(first_page.items) == limit
        assert all(item.cleanup_status == AdminMediaCleanupStatus.ELIGIBLE for item in first_page.items)
        first_ids = {item.media_asset_id for item in first_page.items}
        assert first_ids.issubset(set(eligible_ids))
        assert first_page.next_cursor is not None

        second_page = await usecase.list_assets(
            AdminMediaAssetListRequest(
                owner_user_id=user_id,
                cleanup_status=AdminMediaCleanupStatus.ELIGIBLE,
                limit=limit,
                cursor=first_page.next_cursor,
            )
        )

        assert len(second_page.items) > 0
        second_ids = {item.media_asset_id for item in second_page.items}
        assert all(item.cleanup_status == AdminMediaCleanupStatus.ELIGIBLE for item in second_page.items)

        # No duplicates across the two calls, and every returned page is non-empty
        # (no empty intermediate page is ever surfaced to the caller).
        assert first_ids.isdisjoint(second_ids)

        combined_ids = first_ids | second_ids
        cursor = second_page.next_cursor
        seen_pages = [first_ids, second_ids]
        while cursor is not None:
            next_page = await usecase.list_assets(
                AdminMediaAssetListRequest(
                    owner_user_id=user_id,
                    cleanup_status=AdminMediaCleanupStatus.ELIGIBLE,
                    limit=limit,
                    cursor=cursor,
                )
            )
            assert len(next_page.items) > 0
            next_ids = {item.media_asset_id for item in next_page.items}
            assert next_ids.isdisjoint(combined_ids)
            assert all(item.cleanup_status == AdminMediaCleanupStatus.ELIGIBLE for item in next_page.items)
            combined_ids |= next_ids
            seen_pages.append(next_ids)
            cursor = next_page.next_cursor

        # No gaps: every eligible asset eventually appears across follow-up
        # pages, and non-matching not_scheduled assets never leak into any
        # filtered page.
        assert combined_ids == set(eligible_ids)
        assert combined_ids.isdisjoint(set(not_scheduled_ids))
        assert len(seen_pages) >= 2
    finally:
        await engine.dispose()
