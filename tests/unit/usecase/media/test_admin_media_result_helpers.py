"""Unit tests for admin media result helper functions."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.media_asset_cleanup_repository import (
    AdminMediaAssetRecord,
    AdminMediaClaimedAsset,
    AdminMediaCleanupStatus,
    AdminMediaReferenceStatus,
)
from filomesa.domain.value_objects.media_asset import MediaAssetState, MediaPurpose
from filomesa.domain.value_objects.media_cleanup_policy import MediaCleanupMode, SystemMediaCleanupPolicy
from filomesa.domain.value_objects.media_constraints import MediaKeyBuilder
from filomesa.usecase.media.admin_media_models import (
    AdminMediaItemResultStatus,
    AdminMediaOperationKind,
)
from filomesa.usecase.media.admin_media_result_helpers import (
    asset_items_from_records,
    build_asset_operation_response,
    dry_run_asset_item,
    validate_operation_reason,
)


def _record(
    *,
    media_asset_id: uuid.UUID | None = None,
    owner_user_id: uuid.UUID | None = None,
    state: MediaAssetState = MediaAssetState.PERSISTENT,
    reference_status: AdminMediaReferenceStatus = AdminMediaReferenceStatus.UNREFERENCED,
    unreferenced_since: datetime | None = None,
    orphan_cleanup_claimed_at: datetime | None = None,
) -> AdminMediaAssetRecord:
    return AdminMediaAssetRecord(
        media_asset_id=media_asset_id or uuid.uuid4(),
        owner_user_id=owner_user_id or uuid.uuid4(),
        state=state,
        purpose=MediaPurpose.VISION,
        reference_status=reference_status,
        original_filename="image.jpg",
        source_size_bytes=123,
        stored_size_bytes=456,
        variants_count=2,
        referenced_session_count=0,
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
        expires_at=None,
        unreferenced_since=unreferenced_since,
        orphan_cleanup_claimed_at=orphan_cleanup_claimed_at,
    )


def test_validate_operation_reason_requires_reason_for_non_dry_run() -> None:
    with pytest.raises(AppException) as exc_info:
        validate_operation_reason(False, None)

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_REQUIRED


def test_dry_run_asset_item_skips_missing_record() -> None:
    asset_id = uuid.uuid4()

    item = dry_run_asset_item(asset_id, None, AdminMediaOperationKind.DELETE_ASSETS)

    assert item.status == AdminMediaItemResultStatus.WOULD_SKIP
    assert item.media_asset_id == asset_id


@pytest.mark.parametrize(
    "kind, record, expected_status",
    [
        (
            AdminMediaOperationKind.RETRY_DELETING,
            _record(state=MediaAssetState.DELETING),
            AdminMediaItemResultStatus.WOULD_DELETE,
        ),
        (
            AdminMediaOperationKind.RETRY_DELETING,
            _record(state=MediaAssetState.PERSISTENT),
            AdminMediaItemResultStatus.PROTECTED,
        ),
        (
            AdminMediaOperationKind.DELETE_ASSETS,
            _record(state=MediaAssetState.PERSISTENT, reference_status=AdminMediaReferenceStatus.UNREFERENCED),
            AdminMediaItemResultStatus.WOULD_DELETE,
        ),
        (
            AdminMediaOperationKind.DELETE_ASSETS,
            _record(state=MediaAssetState.PERSISTENT, reference_status=AdminMediaReferenceStatus.IN_USE),
            AdminMediaItemResultStatus.PROTECTED,
        ),
    ],
)
def test_dry_run_asset_item_resolves_status(
    kind: AdminMediaOperationKind,
    record: AdminMediaAssetRecord,
    expected_status: AdminMediaItemResultStatus,
) -> None:
    item = dry_run_asset_item(record.media_asset_id, record, kind)

    assert item.status == expected_status
    assert item.owner_user_id == record.owner_user_id
    assert item.size_bytes == record.stored_size_bytes


def test_build_asset_operation_response_marks_unclaimed_failed_and_skipped_items() -> None:
    owner_id = uuid.uuid4()
    deleted_id = uuid.uuid4()
    failed_id = uuid.uuid4()
    skipped_id = uuid.uuid4()
    protected_id = uuid.uuid4()
    claimed = [
        AdminMediaClaimedAsset(
            media_asset_id=asset_id,
            owner_user_id=owner_id,
            storage_keys=(MediaKeyBuilder.asset(owner_id, asset_id, "original", "jpg"),),
        )
        for asset_id in (deleted_id, failed_id, skipped_id)
    ]

    response = build_asset_operation_response(
        kind=AdminMediaOperationKind.DELETE_ASSETS,
        dry_run=False,
        selected_ids=(deleted_id, failed_id, skipped_id, protected_id),
        claimed=claimed,
        deleted_media_asset_ids={deleted_id},
        storage_error_count=1,
    )

    assert [item.status for item in response.items] == [
        AdminMediaItemResultStatus.DELETED,
        AdminMediaItemResultStatus.FAILED,
        AdminMediaItemResultStatus.SKIPPED,
        AdminMediaItemResultStatus.PROTECTED,
    ]
    assert response.deleted_count == 1
    assert response.failed_count == 1
    assert response.skipped_count == 2


def test_asset_items_from_records_round_trips_admin_record_fields_and_not_scheduled_status() -> None:
    record = _record()

    items = asset_items_from_records(
        [record],
        system_policy=SystemMediaCleanupPolicy(mode=MediaCleanupMode.NEVER),
        effective_policy_by_owner={},
        claim_retry_seconds=900,
        now=datetime(2026, 1, 2, tzinfo=UTC),
    )

    item = items[0]
    record_fields = record.model_dump(exclude={"orphan_cleanup_claimed_at"})
    item_fields = item.model_dump(exclude={"cleanup_status", "cleanup_eligible_at", "cleanup_retry_at"})
    assert item_fields == record_fields
    assert item.cleanup_status == AdminMediaCleanupStatus.NOT_SCHEDULED
    assert item.cleanup_eligible_at is None
    assert item.cleanup_retry_at is None


def test_asset_items_from_records_treats_missing_owner_policy_as_blocked() -> None:
    owner_id = uuid.uuid4()
    record = _record(owner_user_id=owner_id, unreferenced_since=datetime(2026, 1, 1, tzinfo=UTC))

    items = asset_items_from_records(
        [record],
        system_policy=SystemMediaCleanupPolicy(mode=MediaCleanupMode.IMMEDIATE),
        effective_policy_by_owner={},
        claim_retry_seconds=900,
        now=datetime(2026, 1, 2, tzinfo=UTC),
    )

    assert items[0].cleanup_status == AdminMediaCleanupStatus.BLOCKED
    assert items[0].cleanup_eligible_at is None
    assert items[0].cleanup_retry_at is None
