"""Unit tests for the post-commit immediate media cleanup hook."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest

from filomesa.domain.entities.media_asset import MediaAsset, MediaVariant
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.identifiers import UserId
from filomesa.domain.value_objects.media_asset import (
    ImageProperties,
    MediaAssetState,
    MediaProcessingSource,
    MediaPurpose,
    MediaSource,
    MediaVariantKind,
)
from filomesa.domain.value_objects.media_cleanup_policy import (
    MediaCleanupMode,
    SystemMediaCleanupPolicy,
    UserMediaCleanupPolicy,
)
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.domain.value_objects.system_config import SystemConfig
from filomesa.domain.value_objects.user_setting import UserSetting
from filomesa.domain.value_objects.user_settings_groups import MediaCleanupSettingsGroup
from filomesa.usecase.media.delete_after_message_cleanup import cleanup_deleted_message_media
from tests.unit.stubs.unit_of_work import StubUnitOfWork


def _owner_id() -> UserId:
    return uuid.uuid4()


def _add_persistent_asset(uow: StubUnitOfWork, *, owner_id: UserId, key: MediaObjectKey) -> uuid.UUID:
    repo = uow._media_asset  # pyright: ignore[reportAttributeAccessIssue]  # test accesses stub's private field directly
    asset = MediaAsset(
        owner_user_id=owner_id,
        source=MediaSource.UPLOAD,
        purpose=MediaPurpose.VISION,
        processing_source=MediaProcessingSource.RAW,
        state=MediaAssetState.PERSISTENT,
        original_filename="attachment.jpg",
        source_size_bytes=100,
        created_at=datetime.now(UTC),
        variants=[
            MediaVariant(
                purpose=MediaPurpose.VISION,
                kind=MediaVariantKind.ORIGINAL,
                storage_key=key,
                content_type="image/jpeg",
                size_bytes=100,
                image_properties=ImageProperties(width=10, height=10),
            )
        ],
    )
    repo.assets[asset.id] = asset
    repo.unreferenced_since_by_id[asset.id] = datetime.now(UTC)
    return asset.id


@pytest.fixture
def uow() -> StubUnitOfWork:
    return StubUnitOfWork()


@pytest.fixture
def storage() -> AsyncMock:
    return AsyncMock(spec=MediaStorageInterface)


@pytest.mark.asyncio
async def test_returns_immediately_when_storage_is_none(uow: StubUnitOfWork) -> None:
    owner_id = _owner_id()
    key = MediaObjectKey.parse(f"media/{owner_id}/{uuid.uuid4()}/original")

    await cleanup_deleted_message_media(uow=uow, storage=None, user_id=owner_id, media_keys=[key])

    assert uow._committed is False


@pytest.mark.asyncio
async def test_returns_immediately_when_no_media_keys(uow: StubUnitOfWork, storage: AsyncMock) -> None:
    owner_id = _owner_id()

    await cleanup_deleted_message_media(uow=uow, storage=storage, user_id=owner_id, media_keys=[])

    storage.delete_prefix.assert_not_called()
    storage.delete.assert_not_called()


@pytest.mark.asyncio
async def test_skips_cleanup_when_effective_policy_is_not_immediate(uow: StubUnitOfWork, storage: AsyncMock) -> None:
    owner_id = _owner_id()
    key = MediaObjectKey.parse(f"media/{owner_id}/{uuid.uuid4()}/original")
    asset_id = _add_persistent_asset(uow, owner_id=owner_id, key=key)
    await uow.system_config.upsert(
        SystemConfig(media_cleanup_policy=SystemMediaCleanupPolicy(mode=MediaCleanupMode.NEVER))
    )

    await cleanup_deleted_message_media(uow=uow, storage=storage, user_id=owner_id, media_keys=[key])

    storage.delete_prefix.assert_not_called()
    assert uow._media_asset.assets[asset_id].state == MediaAssetState.PERSISTENT  # pyright: ignore[reportAttributeAccessIssue]  # test accesses stub's private field directly


@pytest.mark.asyncio
async def test_skips_cleanup_when_no_asset_ids_resolve(uow: StubUnitOfWork, storage: AsyncMock) -> None:
    owner_id = _owner_id()
    unmatched_key = MediaObjectKey.parse(f"media/{owner_id}/{uuid.uuid4()}/original")
    await uow.system_config.upsert(
        SystemConfig(media_cleanup_policy=SystemMediaCleanupPolicy(mode=MediaCleanupMode.IMMEDIATE))
    )

    await cleanup_deleted_message_media(uow=uow, storage=storage, user_id=owner_id, media_keys=[unmatched_key])

    storage.delete_prefix.assert_not_called()


@pytest.mark.asyncio
async def test_claims_and_deletes_immediately_admitted_asset(uow: StubUnitOfWork, storage: AsyncMock) -> None:
    owner_id = _owner_id()
    key = MediaObjectKey.parse(f"media/{owner_id}/{uuid.uuid4()}/original")
    asset_id = _add_persistent_asset(uow, owner_id=owner_id, key=key)
    await uow.system_config.upsert(
        SystemConfig(media_cleanup_policy=SystemMediaCleanupPolicy(mode=MediaCleanupMode.IMMEDIATE))
    )

    await cleanup_deleted_message_media(uow=uow, storage=storage, user_id=owner_id, media_keys=[key])

    storage.delete_prefix.assert_awaited_once()
    assert asset_id not in uow._media_asset.assets  # pyright: ignore[reportAttributeAccessIssue]  # test accesses stub's private field directly


@pytest.mark.asyncio
async def test_immediate_user_setting_overrides_inherit_default(uow: StubUnitOfWork, storage: AsyncMock) -> None:
    owner_id = _owner_id()
    key = MediaObjectKey.parse(f"media/{owner_id}/{uuid.uuid4()}/original")
    _add_persistent_asset(uow, owner_id=owner_id, key=key)
    await uow.system_config.upsert(
        SystemConfig(media_cleanup_policy=SystemMediaCleanupPolicy(mode=MediaCleanupMode.NEVER))
    )
    await uow.user_setting_command.create(
        UserSetting(
            user_id=owner_id,
            media_cleanup=MediaCleanupSettingsGroup(
                media_cleanup_policy=UserMediaCleanupPolicy(mode=MediaCleanupMode.IMMEDIATE)
            ),
        )
    )

    await cleanup_deleted_message_media(uow=uow, storage=storage, user_id=owner_id, media_keys=[key])

    storage.delete_prefix.assert_awaited_once()


@pytest.mark.asyncio
async def test_swallows_exception_when_resolving_policy_fails(uow: StubUnitOfWork, storage: AsyncMock) -> None:
    owner_id = _owner_id()
    key = MediaObjectKey.parse(f"media/{owner_id}/{uuid.uuid4()}/original")
    uow.system_config.get = AsyncMock(  # pyright: ignore[method-assign]  # test replaces stub method to simulate failure
        spec=uow.system_config.get, side_effect=RuntimeError("boom")
    )

    await cleanup_deleted_message_media(uow=uow, storage=storage, user_id=owner_id, media_keys=[key])

    storage.delete_prefix.assert_not_called()


@pytest.mark.asyncio
async def test_swallows_exception_when_targeted_cleanup_fails(uow: StubUnitOfWork, storage: AsyncMock) -> None:
    owner_id = _owner_id()
    key = MediaObjectKey.parse(f"media/{owner_id}/{uuid.uuid4()}/original")
    _add_persistent_asset(uow, owner_id=owner_id, key=key)
    await uow.system_config.upsert(
        SystemConfig(media_cleanup_policy=SystemMediaCleanupPolicy(mode=MediaCleanupMode.IMMEDIATE))
    )
    uow.media_asset_cleanup.claim_orphan_assets = AsyncMock(  # pyright: ignore[method-assign]  # test replaces stub method to simulate failure
        spec=uow.media_asset_cleanup.claim_orphan_assets, side_effect=RuntimeError("claim failed")
    )

    await cleanup_deleted_message_media(uow=uow, storage=storage, user_id=owner_id, media_keys=[key])

    storage.delete_prefix.assert_not_called()
