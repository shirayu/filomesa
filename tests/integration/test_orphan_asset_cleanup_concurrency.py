"""Real-PostgreSQL concurrency coverage for DB-driven orphan asset cleanup.

Two contracts from `filomesa/usecase/media/orphan_asset_cleanup.py` cannot be
proven by unit tests against a stub UnitOfWork, because they depend on real row
locking and a real DB clock:

* `claim_orphan_assets` uses `SELECT ... FOR UPDATE SKIP LOCKED` to atomically
  re-validate PERSISTENT/unreferenced/unclaimed state and transition to
  DELETING; two concurrent claimers racing for the same asset id must produce
  exactly one winner, never both or neither.
* The system policy is sampled once per run, before the first candidate page
  is read (see `CleanupOrphanedMediaAssetsUseCase._sample_system_policy`). A
  policy change committed *before* that sample is honored by the run; a change
  committed *after* the sample does not retroactively cancel an admission
  already computed from the pre-change policy, even though the claim
  transaction itself commits later.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.identifiers import MediaAssetId
from filomesa.domain.value_objects.media_asset import MediaAssetState, MediaPurpose
from filomesa.domain.value_objects.media_cleanup_policy import MediaCleanupMode, SystemMediaCleanupPolicy
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.domain.value_objects.system_config import SystemConfig
from filomesa.infrastructure.database.media_models import MediaAssetModel
from filomesa.infrastructure.database.repositories.media_asset_cleanup import MediaAssetCleanupRepositoryImpl
from filomesa.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
from filomesa.usecase.media.orphan_asset_cleanup import (
    CleanupOrphanedMediaAssetsUseCase,
    CleanupOrphanedMediaAssetsUseCaseRequest,
)
from tests.integration.conftest import create_test_user
from tests.integration.media_asset_cleanup_test_support import insert_media_asset


def _session_factory(database_url: str) -> Callable[[], AsyncSession]:
    engine = create_async_engine(database_url)

    def factory() -> AsyncSession:
        return AsyncSession(engine, expire_on_commit=False)

    return factory


@pytest.mark.asyncio
async def test_concurrent_claim_of_same_asset_has_exactly_one_winner(
    isolated_database_url: str,
) -> None:
    """Two concurrent `claim_orphan_assets` calls for the same asset never both win."""
    engine = create_async_engine(isolated_database_url)
    try:
        async with AsyncSession(engine, expire_on_commit=False) as seed_session:
            user_id = await create_test_user(seed_session)
            asset_id = await insert_media_asset(
                seed_session,
                user_id=user_id,
                purpose=MediaPurpose.VISION,
                filename="race.jpg",
                source_size=100,
                created_at=datetime.now(UTC),
                variant_sizes=(50,),
                state=MediaAssetState.PERSISTENT,
            )
            asset = await seed_session.get(MediaAssetModel, asset_id)
            assert asset is not None
            asset.unreferenced_since = datetime.now(UTC) - timedelta(hours=1)
            seed_session.add(asset)
            await seed_session.commit()

        barrier = asyncio.Barrier(2)

        async def claim_once() -> list[tuple[MediaAssetId, list[MediaObjectKey]]]:
            async with AsyncSession(engine, expire_on_commit=False) as session:
                repository = MediaAssetCleanupRepositoryImpl(session)
                await barrier.wait()
                claimed = await repository.claim_orphan_assets([asset_id], admission_now=datetime.now(UTC))
                # Widen the window between the claim statement and its commit so
                # a claimer without a real row lock would overlap the other
                # claimer's read instead of serializing behind its commit.
                await asyncio.sleep(0.1)  # lint: allow-real-sleep - widen the real DB claim race window
                await session.commit()
                return claimed

        first, second = await asyncio.gather(claim_once(), claim_once())

        # SKIP LOCKED serializes the two claimers: whichever transaction's SELECT
        # FOR UPDATE lands first wins, and the loser observes zero claimable rows
        # because the row is already gone (or already DELETING) by the time its
        # own SELECT runs. Never both winners, never both losers.
        assert (len(first), len(second)) in {(1, 0), (0, 1)}

        async with AsyncSession(engine, expire_on_commit=False) as verify_session:
            final_asset = await verify_session.get(MediaAssetModel, asset_id)
            assert final_asset is not None
            assert final_asset.state == MediaAssetState.DELETING
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_policy_change_before_sample_is_honored(isolated_database_url: str) -> None:
    """A NEVER->IMMEDIATE policy change committed before the run's sample is picked up."""
    engine = create_async_engine(isolated_database_url)
    try:
        async with AsyncSession(engine, expire_on_commit=False) as seed_session:
            user_id = await create_test_user(seed_session)
            asset_id = await insert_media_asset(
                seed_session,
                user_id=user_id,
                purpose=MediaPurpose.VISION,
                filename="pre-sample.jpg",
                source_size=100,
                created_at=datetime.now(UTC),
                variant_sizes=(50,),
                state=MediaAssetState.PERSISTENT,
            )
            asset = await seed_session.get(MediaAssetModel, asset_id)
            assert asset is not None
            asset.unreferenced_since = datetime.now(UTC) - timedelta(hours=1)
            seed_session.add(asset)
            await seed_session.commit()

            # Commit an IMMEDIATE policy before the run below samples it.
            uow = SqlAlchemyUnitOfWork(_session_factory(isolated_database_url))
            async with uow:
                await uow.system_config.upsert(
                    SystemConfig(media_cleanup_policy=SystemMediaCleanupPolicy(mode=MediaCleanupMode.IMMEDIATE))
                )
                await uow.commit()

        usecase = CleanupOrphanedMediaAssetsUseCase(
            SqlAlchemyUnitOfWork(_session_factory(isolated_database_url)), AsyncMock(spec=MediaStorageInterface)
        )
        result = await usecase.execute(CleanupOrphanedMediaAssetsUseCaseRequest())

        assert result.claimed_count == 1
        async with AsyncSession(engine, expire_on_commit=False) as verify_session:
            final_asset = await verify_session.get(MediaAssetModel, asset_id)
            assert final_asset is None
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_policy_change_after_sample_does_not_cancel_in_flight_admission(
    isolated_database_url: str,
) -> None:
    """An IMMEDIATE->NEVER policy change committed after the run's sample does not
    retroactively block that run's admission, even though its claim transaction
    commits after the concurrent policy write.
    """
    engine = create_async_engine(isolated_database_url)
    try:
        async with AsyncSession(engine, expire_on_commit=False) as seed_session:
            user_id = await create_test_user(seed_session)
            asset_id = await insert_media_asset(
                seed_session,
                user_id=user_id,
                purpose=MediaPurpose.VISION,
                filename="post-sample.jpg",
                source_size=100,
                created_at=datetime.now(UTC),
                variant_sizes=(50,),
                state=MediaAssetState.PERSISTENT,
            )
            asset = await seed_session.get(MediaAssetModel, asset_id)
            assert asset is not None
            asset.unreferenced_since = datetime.now(UTC) - timedelta(hours=1)
            seed_session.add(asset)
            await seed_session.commit()

            uow = SqlAlchemyUnitOfWork(_session_factory(isolated_database_url))
            async with uow:
                await uow.system_config.upsert(
                    SystemConfig(media_cleanup_policy=SystemMediaCleanupPolicy(mode=MediaCleanupMode.IMMEDIATE))
                )
                await uow.commit()

        sampled_event = asyncio.Event()

        class _SignalingUseCase(CleanupOrphanedMediaAssetsUseCase):
            """Signals right after the run-start policy sample so the test can
            deterministically land a concurrent policy write in the exact gap the
            sample-once contract must be immune to, instead of guessing at timing
            with a sleep."""

            async def _sample_system_policy(self) -> SystemMediaCleanupPolicy:
                policy = await super()._sample_system_policy()
                sampled_event.set()
                return policy

        usecase = _SignalingUseCase(
            SqlAlchemyUnitOfWork(_session_factory(isolated_database_url)), AsyncMock(spec=MediaStorageInterface)
        )

        async def flip_policy_to_never() -> None:
            await sampled_event.wait()
            uow = SqlAlchemyUnitOfWork(_session_factory(isolated_database_url))
            async with uow:
                await uow.system_config.upsert(
                    SystemConfig(media_cleanup_policy=SystemMediaCleanupPolicy(mode=MediaCleanupMode.NEVER))
                )
                await uow.commit()

        result, _ = await asyncio.gather(
            usecase.execute(CleanupOrphanedMediaAssetsUseCaseRequest()),
            flip_policy_to_never(),
        )

        assert result.claimed_count == 1
        async with AsyncSession(engine, expire_on_commit=False) as verify_session:
            final_asset = await verify_session.get(MediaAssetModel, asset_id)
            assert final_asset is None
    finally:
        await engine.dispose()
