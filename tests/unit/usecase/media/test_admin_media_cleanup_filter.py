"""Unit tests for admin media cleanup-status policy resolution helpers."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest

from filomesa.domain.repositories.media_asset_cleanup_repository import (
    AdminMediaAssetRecord,
    AdminMediaReferenceStatus,
)
from filomesa.domain.value_objects.media_asset import MediaAssetState, MediaPurpose
from filomesa.domain.value_objects.media_cleanup_policy import (
    MediaCleanupMode,
    SystemMediaCleanupPolicy,
    UserMediaCleanupPolicy,
)
from filomesa.domain.value_objects.user_setting import UserSetting
from filomesa.domain.value_objects.user_settings_groups import MediaCleanupSettingsGroup
from filomesa.usecase.media.admin_media_cleanup_filter import resolve_effective_policies
from tests.unit.stubs.unit_of_work import StubUnitOfWork


def _record(*, owner_user_id: uuid.UUID) -> AdminMediaAssetRecord:
    return AdminMediaAssetRecord(
        media_asset_id=uuid.uuid4(),
        owner_user_id=owner_user_id,
        state=MediaAssetState.PERSISTENT,
        purpose=MediaPurpose.VISION,
        reference_status=AdminMediaReferenceStatus.UNREFERENCED,
        original_filename="image.jpg",
        source_size_bytes=123,
        stored_size_bytes=456,
        variants_count=1,
        referenced_session_count=0,
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
        expires_at=None,
        unreferenced_since=None,
        orphan_cleanup_claimed_at=None,
    )


@pytest.fixture
def uow() -> StubUnitOfWork:
    return StubUnitOfWork()


@pytest.mark.asyncio
async def test_resolve_effective_policies_returns_empty_for_no_records(uow: StubUnitOfWork) -> None:
    system_policy = SystemMediaCleanupPolicy(mode=MediaCleanupMode.NEVER)

    result = await resolve_effective_policies(uow, system_policy, ())

    assert result == {}


@pytest.mark.asyncio
async def test_resolve_effective_policies_resolves_default_and_stored_settings(uow: StubUnitOfWork) -> None:
    owner_with_setting = uuid.uuid4()
    owner_without_setting = uuid.uuid4()
    await uow.user_setting_command.create(
        UserSetting(
            user_id=owner_with_setting,
            media_cleanup=MediaCleanupSettingsGroup(
                media_cleanup_policy=UserMediaCleanupPolicy(mode=MediaCleanupMode.IMMEDIATE)
            ),
        )
    )
    system_policy = SystemMediaCleanupPolicy(mode=MediaCleanupMode.NEVER)
    records = (_record(owner_user_id=owner_with_setting), _record(owner_user_id=owner_without_setting))

    result = await resolve_effective_policies(uow, system_policy, records)

    assert result[owner_with_setting].mode == MediaCleanupMode.IMMEDIATE
    assert result[owner_without_setting].mode == MediaCleanupMode.NEVER


@pytest.mark.asyncio
async def test_resolve_effective_policies_skips_owner_with_invalid_policy_combination(uow: StubUnitOfWork) -> None:
    blocked_owner = uuid.uuid4()
    ok_owner = uuid.uuid4()
    await uow.user_setting_command.create(
        UserSetting(
            user_id=blocked_owner,
            media_cleanup=MediaCleanupSettingsGroup(
                media_cleanup_policy=UserMediaCleanupPolicy(mode=MediaCleanupMode.DELAYED, delayed_seconds=3600)
            ),
        )
    )
    system_policy = SystemMediaCleanupPolicy(mode=MediaCleanupMode.NEVER)
    records = (_record(owner_user_id=blocked_owner), _record(owner_user_id=ok_owner))

    result = await resolve_effective_policies(uow, system_policy, records)

    assert blocked_owner not in result
    assert result[ok_owner].mode == MediaCleanupMode.NEVER
