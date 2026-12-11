"""Unit tests for CleanupOrphanedMediaAssetsUseCase and TargetedOrphanCleanupUseCase."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from filomesa.domain.entities.media_asset import MediaAsset, MediaVariant
from filomesa.domain.value_objects.identifiers import UserId, generate_media_asset_id
from filomesa.domain.value_objects.media_asset import (
    ImageProperties,
    MediaAssetState,
    MediaProcessingSource,
    MediaPurpose,
    MediaSource,
    MediaVariantKind,
)
from filomesa.domain.value_objects.media_cleanup_policy import MediaCleanupMode, SystemMediaCleanupPolicy
from filomesa.domain.value_objects.media_object_key import MediaObjectKey, MediaObjectPrefix
from filomesa.domain.value_objects.system_config import SystemConfig
from filomesa.domain.value_objects.user_setting import UserSetting
from filomesa.usecase.media.orphan_asset_cleanup import (
    CleanupOrphanedMediaAssetsUseCase,
    CleanupOrphanedMediaAssetsUseCaseRequest,
    _is_admitted_now,
)
from filomesa.usecase.media.targeted_orphan_cleanup import (
    TargetedOrphanCleanupUseCase,
    TargetedOrphanCleanupUseCaseRequest,
)
from tests.fakes.media_storage import MediaStorageTestDouble
from tests.unit.stubs.unit_of_work import StubUnitOfWork


class FakeStorage(MediaStorageTestDouble):
    def __init__(self) -> None:
        self.deleted_prefixes: list[str] = []
        self.fail_on_delete_prefix: bool = False

    async def delete_prefix(self, prefix: MediaObjectPrefix) -> None:
        if self.fail_on_delete_prefix:
            raise OSError("simulated delete failure")
        self.deleted_prefixes.append(prefix.to_wire_value())


@pytest.fixture
def uow() -> StubUnitOfWork:
    return StubUnitOfWork()


@pytest.fixture
def storage() -> FakeStorage:
    return FakeStorage()


def _owner_id() -> UserId:
    return uuid.uuid4()


def _add_persistent_asset(
    uow: StubUnitOfWork,
    *,
    owner_id: UserId,
    unreferenced_since: datetime,
    asset_id: uuid.UUID | None = None,
) -> uuid.UUID:
    repo = uow._media_asset  # pyright: ignore[reportAttributeAccessIssue]  # test reaches into StubUnitOfWork internals not on the protocol
    asset = MediaAsset(
        id=asset_id if asset_id is not None else generate_media_asset_id(),
        owner_user_id=owner_id,
        source=MediaSource.UPLOAD,
        purpose=MediaPurpose.VISION,
        processing_source=MediaProcessingSource.RAW,
        state=MediaAssetState.PERSISTENT,
        original_filename="orphan.jpg",
        source_size_bytes=100,
        created_at=datetime.now(UTC),
        variants=[
            MediaVariant(
                purpose=MediaPurpose.VISION,
                kind=MediaVariantKind.ORIGINAL,
                storage_key=MediaObjectKey.parse(f"media/{owner_id}/placeholder/original"),
                content_type="image/jpeg",
                size_bytes=100,
                image_properties=ImageProperties(width=10, height=10),
            )
        ],
    )
    repo.assets[asset.id] = asset
    repo.unreferenced_since_by_id[asset.id] = unreferenced_since
    return asset.id


class TestIsAdmittedNow:
    """Literal policy table for the admission predicate."""

    def test_never_mode_is_never_admitted(self) -> None:
        policy = SystemMediaCleanupPolicy(mode=MediaCleanupMode.NEVER)
        now = datetime.now(UTC)
        assert (
            _is_admitted_now(effective_policy=policy, unreferenced_since=now - timedelta(days=999), admission_now=now)
            is False
        )

    def test_immediate_mode_is_always_admitted(self) -> None:
        policy = SystemMediaCleanupPolicy(mode=MediaCleanupMode.IMMEDIATE)
        now = datetime.now(UTC)
        assert _is_admitted_now(effective_policy=policy, unreferenced_since=now, admission_now=now) is True

    def test_delayed_mode_boundary_equal_is_admitted(self) -> None:
        policy = SystemMediaCleanupPolicy(mode=MediaCleanupMode.DELAYED, delayed_seconds=60)
        unreferenced_since = datetime(2026, 1, 1, tzinfo=UTC)
        admission_now = unreferenced_since + timedelta(seconds=60)
        assert (
            _is_admitted_now(
                effective_policy=policy, unreferenced_since=unreferenced_since, admission_now=admission_now
            )
            is True
        )

    def test_delayed_mode_one_second_before_boundary_is_not_admitted(self) -> None:
        policy = SystemMediaCleanupPolicy(mode=MediaCleanupMode.DELAYED, delayed_seconds=60)
        unreferenced_since = datetime(2026, 1, 1, tzinfo=UTC)
        admission_now = unreferenced_since + timedelta(seconds=59)
        assert (
            _is_admitted_now(
                effective_policy=policy, unreferenced_since=unreferenced_since, admission_now=admission_now
            )
            is False
        )


@pytest.mark.asyncio
async def test_no_candidates_returns_zero_counts_and_completed_pass(uow: StubUnitOfWork, storage: FakeStorage) -> None:
    usecase = CleanupOrphanedMediaAssetsUseCase(uow, storage)
    result = await usecase.execute(CleanupOrphanedMediaAssetsUseCaseRequest())

    assert result.candidate_count == 0
    assert result.claimed_count == 0
    assert result.deleted_count == 0
    assert result.inventory_pass_completed is True


@pytest.mark.asyncio
async def test_immediate_system_policy_claims_and_deletes(uow: StubUnitOfWork, storage: FakeStorage) -> None:
    owner_id = _owner_id()
    uow._system_config._config = SystemConfig(  # pyright: ignore[reportAttributeAccessIssue]  # test reaches into StubUnitOfWork internals not on the protocol
        media_cleanup_policy=SystemMediaCleanupPolicy(mode=MediaCleanupMode.IMMEDIATE)
    )
    asset_id = _add_persistent_asset(uow, owner_id=owner_id, unreferenced_since=datetime.now(UTC))

    usecase = CleanupOrphanedMediaAssetsUseCase(uow, storage)
    result = await usecase.execute(CleanupOrphanedMediaAssetsUseCaseRequest())

    assert result.candidate_count == 1
    assert result.claimed_count == 1
    assert result.deleted_count == 1
    assert result.blocked_count == 0
    repo = uow._media_asset  # pyright: ignore[reportAttributeAccessIssue]  # test reaches into StubUnitOfWork internals not on the protocol
    assert asset_id not in repo.assets


@pytest.mark.asyncio
async def test_never_system_policy_blocks_candidate(uow: StubUnitOfWork, storage: FakeStorage) -> None:
    owner_id = _owner_id()
    uow._system_config._config = SystemConfig(  # pyright: ignore[reportAttributeAccessIssue]  # test reaches into StubUnitOfWork internals not on the protocol
        media_cleanup_policy=SystemMediaCleanupPolicy(mode=MediaCleanupMode.NEVER)
    )
    asset_id = _add_persistent_asset(uow, owner_id=owner_id, unreferenced_since=datetime.now(UTC) - timedelta(days=365))

    usecase = CleanupOrphanedMediaAssetsUseCase(uow, storage)
    result = await usecase.execute(CleanupOrphanedMediaAssetsUseCaseRequest())

    assert result.candidate_count == 1
    assert result.blocked_count == 1
    assert result.claimed_count == 0
    assert result.deleted_count == 0
    repo = uow._media_asset  # pyright: ignore[reportAttributeAccessIssue]  # test reaches into StubUnitOfWork internals not on the protocol
    assert asset_id in repo.assets
    assert repo.assets[asset_id].state == MediaAssetState.PERSISTENT


@pytest.mark.asyncio
async def test_invalid_stored_user_policy_is_blocked_not_raised(uow: StubUnitOfWork, storage: FakeStorage) -> None:
    """A stored 'delayed' user setting invalid under a 'never' system policy blocks, rather than crashing.

    This exercises the AppException path in _evaluate_page: derive_effective_media_cleanup_policy
    raises for delayed-under-never, and the usecase must catch it and count the candidate as blocked.
    """
    owner_id = _owner_id()
    uow._system_config._config = SystemConfig(  # pyright: ignore[reportAttributeAccessIssue]  # test reaches into StubUnitOfWork internals not on the protocol
        media_cleanup_policy=SystemMediaCleanupPolicy(mode=MediaCleanupMode.NEVER)
    )
    uow._user_setting_query._settings[owner_id] = UserSetting.model_validate(  # pyright: ignore[reportAttributeAccessIssue]  # test reaches into StubUnitOfWork internals not on the protocol
        {"user_id": owner_id, "media_cleanup": {"media_cleanup_policy": {"mode": "delayed", "delayed_seconds": 3600}}}
    )
    asset_id = _add_persistent_asset(uow, owner_id=owner_id, unreferenced_since=datetime.now(UTC) - timedelta(days=365))

    usecase = CleanupOrphanedMediaAssetsUseCase(uow, storage)
    result = await usecase.execute(CleanupOrphanedMediaAssetsUseCaseRequest())

    assert result.blocked_count == 1
    assert result.claimed_count == 0
    repo = uow._media_asset  # pyright: ignore[reportAttributeAccessIssue]  # test reaches into StubUnitOfWork internals not on the protocol
    assert asset_id in repo.assets


@pytest.mark.asyncio
async def test_delayed_policy_not_yet_elapsed_blocks_candidate(uow: StubUnitOfWork, storage: FakeStorage) -> None:
    owner_id = _owner_id()
    uow._system_config._config = SystemConfig(  # pyright: ignore[reportAttributeAccessIssue]  # test reaches into StubUnitOfWork internals not on the protocol
        media_cleanup_policy=SystemMediaCleanupPolicy(mode=MediaCleanupMode.DELAYED, delayed_seconds=3600)
    )
    asset_id = _add_persistent_asset(uow, owner_id=owner_id, unreferenced_since=datetime.now(UTC))

    usecase = CleanupOrphanedMediaAssetsUseCase(uow, storage)
    result = await usecase.execute(CleanupOrphanedMediaAssetsUseCaseRequest())

    assert result.blocked_count == 1
    assert result.claimed_count == 0
    repo = uow._media_asset  # pyright: ignore[reportAttributeAccessIssue]  # test reaches into StubUnitOfWork internals not on the protocol
    assert asset_id in repo.assets


@pytest.mark.asyncio
async def test_delayed_policy_elapsed_claims_candidate(uow: StubUnitOfWork, storage: FakeStorage) -> None:
    owner_id = _owner_id()
    uow._system_config._config = SystemConfig(  # pyright: ignore[reportAttributeAccessIssue]  # test reaches into StubUnitOfWork internals not on the protocol
        media_cleanup_policy=SystemMediaCleanupPolicy(mode=MediaCleanupMode.DELAYED, delayed_seconds=1)
    )
    asset_id = _add_persistent_asset(uow, owner_id=owner_id, unreferenced_since=datetime.now(UTC) - timedelta(hours=1))

    usecase = CleanupOrphanedMediaAssetsUseCase(uow, storage)
    result = await usecase.execute(CleanupOrphanedMediaAssetsUseCaseRequest())

    assert result.claimed_count == 1
    assert result.deleted_count == 1
    repo = uow._media_asset  # pyright: ignore[reportAttributeAccessIssue]  # test reaches into StubUnitOfWork internals not on the protocol
    assert asset_id not in repo.assets


@pytest.mark.asyncio
async def test_user_immediate_setting_overrides_never_system_policy(uow: StubUnitOfWork, storage: FakeStorage) -> None:
    """An explicit user 'immediate' setting is honored even when system policy is 'never'."""
    owner_id = _owner_id()
    uow._system_config._config = SystemConfig(  # pyright: ignore[reportAttributeAccessIssue]  # test reaches into StubUnitOfWork internals not on the protocol
        media_cleanup_policy=SystemMediaCleanupPolicy(mode=MediaCleanupMode.NEVER)
    )
    uow._user_setting_query._settings[owner_id] = UserSetting.model_validate(  # pyright: ignore[reportAttributeAccessIssue]  # test reaches into StubUnitOfWork internals not on the protocol
        {"user_id": owner_id, "media_cleanup": {"media_cleanup_policy": {"mode": "immediate"}}}
    )
    asset_id = _add_persistent_asset(uow, owner_id=owner_id, unreferenced_since=datetime.now(UTC))

    usecase = CleanupOrphanedMediaAssetsUseCase(uow, storage)
    result = await usecase.execute(CleanupOrphanedMediaAssetsUseCaseRequest())

    assert result.claimed_count == 1
    repo = uow._media_asset  # pyright: ignore[reportAttributeAccessIssue]  # test reaches into StubUnitOfWork internals not on the protocol
    assert asset_id not in repo.assets


@pytest.mark.asyncio
async def test_storage_failure_leaves_asset_in_deleting_state(uow: StubUnitOfWork, storage: FakeStorage) -> None:
    owner_id = _owner_id()
    uow._system_config._config = SystemConfig(  # pyright: ignore[reportAttributeAccessIssue]  # test reaches into StubUnitOfWork internals not on the protocol
        media_cleanup_policy=SystemMediaCleanupPolicy(mode=MediaCleanupMode.IMMEDIATE)
    )
    asset_id = _add_persistent_asset(uow, owner_id=owner_id, unreferenced_since=datetime.now(UTC))
    storage.fail_on_delete_prefix = True

    usecase = CleanupOrphanedMediaAssetsUseCase(uow, storage)
    result = await usecase.execute(CleanupOrphanedMediaAssetsUseCaseRequest())

    assert result.claimed_count == 1
    assert result.deleted_count == 0
    assert result.error_count == 1
    repo = uow._media_asset  # pyright: ignore[reportAttributeAccessIssue]  # test reaches into StubUnitOfWork internals not on the protocol
    assert asset_id in repo.assets
    assert repo.assets[asset_id].state == MediaAssetState.DELETING


@pytest.mark.asyncio
async def test_stale_claim_is_retried_and_completed(uow: StubUnitOfWork, storage: FakeStorage) -> None:
    """A DELETING row whose orphan claim is older than claim_retry_seconds is reclaimed."""
    owner_id = _owner_id()
    uow._system_config._config = SystemConfig(  # pyright: ignore[reportAttributeAccessIssue]  # test reaches into StubUnitOfWork internals not on the protocol
        media_cleanup_policy=SystemMediaCleanupPolicy(mode=MediaCleanupMode.NEVER)
    )
    repo = uow._media_asset  # pyright: ignore[reportAttributeAccessIssue]  # test reaches into StubUnitOfWork internals not on the protocol
    asset = MediaAsset(
        owner_user_id=owner_id,
        source=MediaSource.UPLOAD,
        purpose=MediaPurpose.VISION,
        processing_source=MediaProcessingSource.RAW,
        state=MediaAssetState.DELETING,
        original_filename="stale.jpg",
        source_size_bytes=100,
        created_at=datetime.now(UTC),
        variants=[
            MediaVariant(
                purpose=MediaPurpose.VISION,
                kind=MediaVariantKind.ORIGINAL,
                storage_key=MediaObjectKey.parse(f"media/{owner_id}/stale/original"),
                content_type="image/jpeg",
                size_bytes=100,
                image_properties=ImageProperties(width=10, height=10),
            )
        ],
    )
    repo.assets[asset.id] = asset
    repo.orphan_cleanup_claimed_at_by_id[asset.id] = datetime.now(UTC) - timedelta(hours=2)
    repo.db_now = datetime.now(UTC)

    usecase = CleanupOrphanedMediaAssetsUseCase(uow, storage)
    result = await usecase.execute(CleanupOrphanedMediaAssetsUseCaseRequest(claim_retry_seconds=60))

    assert result.retried_count == 1
    assert asset.id not in repo.assets


@pytest.mark.asyncio
async def test_fresh_claim_is_not_retried(uow: StubUnitOfWork, storage: FakeStorage) -> None:
    """A DELETING row claimed more recently than claim_retry_seconds is left alone."""
    owner_id = _owner_id()
    uow._system_config._config = SystemConfig(  # pyright: ignore[reportAttributeAccessIssue]  # test reaches into StubUnitOfWork internals not on the protocol
        media_cleanup_policy=SystemMediaCleanupPolicy(mode=MediaCleanupMode.NEVER)
    )
    repo = uow._media_asset  # pyright: ignore[reportAttributeAccessIssue]  # test reaches into StubUnitOfWork internals not on the protocol
    asset = MediaAsset(
        owner_user_id=owner_id,
        source=MediaSource.UPLOAD,
        purpose=MediaPurpose.VISION,
        processing_source=MediaProcessingSource.RAW,
        state=MediaAssetState.DELETING,
        original_filename="fresh.jpg",
        source_size_bytes=100,
        created_at=datetime.now(UTC),
        variants=[
            MediaVariant(
                purpose=MediaPurpose.VISION,
                kind=MediaVariantKind.ORIGINAL,
                storage_key=MediaObjectKey.parse(f"media/{owner_id}/fresh/original"),
                content_type="image/jpeg",
                size_bytes=100,
                image_properties=ImageProperties(width=10, height=10),
            )
        ],
    )
    repo.assets[asset.id] = asset
    repo.orphan_cleanup_claimed_at_by_id[asset.id] = datetime.now(UTC) - timedelta(seconds=5)
    repo.db_now = datetime.now(UTC)

    usecase = CleanupOrphanedMediaAssetsUseCase(uow, storage)
    result = await usecase.execute(CleanupOrphanedMediaAssetsUseCaseRequest(claim_retry_seconds=3600))

    assert result.retried_count == 0
    assert asset.id in repo.assets
    assert repo.assets[asset.id].state == MediaAssetState.DELETING


@pytest.mark.asyncio
async def test_multi_page_walk_does_not_skip_later_eligible_page(uow: StubUnitOfWork, storage: FakeStorage) -> None:
    """A page of only blocked candidates does not stop the walk before a later eligible page."""
    owner_id = _owner_id()
    uow._system_config._config = SystemConfig(  # pyright: ignore[reportAttributeAccessIssue]  # test reaches into StubUnitOfWork internals not on the protocol
        media_cleanup_policy=SystemMediaCleanupPolicy(mode=MediaCleanupMode.DELAYED, delayed_seconds=3600)
    )
    # StubMediaAssetRepository pages candidates ordered by sorted str(id). Use explicit ids at
    # opposite ends of the UUID string ordering (instead of retrying random uuid4() values) so the
    # two candidates are deterministically split across pages by candidate_page_limit=1.
    blocked_id = uuid.UUID("00000000-0000-0000-0000-000000000000")
    eligible_id = uuid.UUID("ffffffff-ffff-ffff-ffff-ffffffffffff")
    _add_persistent_asset(uow, owner_id=owner_id, unreferenced_since=datetime.now(UTC), asset_id=blocked_id)
    _add_persistent_asset(
        uow,
        owner_id=owner_id,
        unreferenced_since=datetime.now(UTC) - timedelta(hours=2),
        asset_id=eligible_id,
    )

    usecase = CleanupOrphanedMediaAssetsUseCase(uow, storage)
    result = await usecase.execute(CleanupOrphanedMediaAssetsUseCaseRequest(candidate_page_limit=1))

    assert result.inventory_pass_completed is True
    repo = uow._media_asset  # pyright: ignore[reportAttributeAccessIssue]  # test reaches into StubUnitOfWork internals not on the protocol
    assert blocked_id in repo.assets
    assert eligible_id not in repo.assets


@pytest.mark.asyncio
async def test_claim_batch_limit_stops_walk_before_scanning_further_pages(
    uow: StubUnitOfWork, storage: FakeStorage
) -> None:
    """Reaching claim_batch_limit exits the while loop without scanning a later page."""
    owner_id = _owner_id()
    uow._system_config._config = SystemConfig(  # pyright: ignore[reportAttributeAccessIssue]  # test reaches into StubUnitOfWork internals not on the protocol
        media_cleanup_policy=SystemMediaCleanupPolicy(mode=MediaCleanupMode.IMMEDIATE)
    )
    candidate_ids = [
        _add_persistent_asset(uow, owner_id=owner_id, unreferenced_since=datetime.now(UTC)) for _ in range(2)
    ]
    first_id, second_id = sorted(candidate_ids, key=str)

    usecase = CleanupOrphanedMediaAssetsUseCase(uow, storage)
    result = await usecase.execute(
        CleanupOrphanedMediaAssetsUseCaseRequest(candidate_page_limit=1, claim_batch_limit=1)
    )

    assert result.claimed_count == 1
    assert result.inventory_pass_completed is False
    repo = uow._media_asset  # pyright: ignore[reportAttributeAccessIssue]  # test reaches into StubUnitOfWork internals not on the protocol
    assert first_id not in repo.assets
    assert second_id in repo.assets


class TestTargetedOrphanCleanupUseCase:
    """The immediate post-commit fast path uses the shared claim primitive."""

    @pytest.mark.asyncio
    async def test_claims_and_deletes_known_asset(self, uow: StubUnitOfWork, storage: FakeStorage) -> None:
        owner_id = _owner_id()
        asset_id = _add_persistent_asset(uow, owner_id=owner_id, unreferenced_since=datetime.now(UTC))

        usecase = TargetedOrphanCleanupUseCase(uow, storage)
        async with uow:
            result = await usecase.execute(TargetedOrphanCleanupUseCaseRequest(media_asset_ids=(asset_id,)))

        assert result.deleted_count == 1
        assert result.error_count == 0
        repo = uow._media_asset  # pyright: ignore[reportAttributeAccessIssue]  # test reaches into StubUnitOfWork internals not on the protocol
        assert asset_id not in repo.assets

    @pytest.mark.asyncio
    async def test_re_referenced_asset_is_not_claimed(self, uow: StubUnitOfWork, storage: FakeStorage) -> None:
        """A re-reference race that clears unreferenced_since must not be claimed."""
        owner_id = _owner_id()
        repo = uow._media_asset  # pyright: ignore[reportAttributeAccessIssue]  # test reaches into StubUnitOfWork internals not on the protocol
        asset_id = _add_persistent_asset(uow, owner_id=owner_id, unreferenced_since=datetime.now(UTC))
        del repo.unreferenced_since_by_id[asset_id]

        usecase = TargetedOrphanCleanupUseCase(uow, storage)
        async with uow:
            result = await usecase.execute(TargetedOrphanCleanupUseCaseRequest(media_asset_ids=(asset_id,)))

        assert result.deleted_count == 0
        assert asset_id in repo.assets
        assert repo.assets[asset_id].state == MediaAssetState.PERSISTENT

    @pytest.mark.asyncio
    async def test_empty_asset_id_list_is_a_no_op(self, uow: StubUnitOfWork, storage: FakeStorage) -> None:
        usecase = TargetedOrphanCleanupUseCase(uow, storage)
        async with uow:
            result = await usecase.execute(TargetedOrphanCleanupUseCaseRequest(media_asset_ids=()))

        assert result.claimed_count == 0
        assert result.deleted_count == 0
        assert result.error_count == 0
