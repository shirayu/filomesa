"""Result builders for admin media use cases."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Sequence
from datetime import datetime

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.media_asset_cleanup_repository import (
    AdminMediaAssetRecord,
    AdminMediaClaimedAsset,
    AdminMediaCleanupStatus,
    AdminMediaReferenceStatus,
)
from filomesa.domain.value_objects.identifiers import DurationSeconds, MediaAssetId, UserId
from filomesa.domain.value_objects.media_asset import MediaAssetState
from filomesa.domain.value_objects.media_cleanup_policy import MediaCleanupPolicy, SystemMediaCleanupPolicy
from filomesa.usecase.media.admin_media_cleanup_status import (
    AdminMediaCleanupProjection,
    derive_admin_media_cleanup_projection,
)
from filomesa.usecase.media.admin_media_models import (
    AdminMediaAssetItem,
    AdminMediaItemResultStatus,
    AdminMediaOperationItem,
    AdminMediaOperationKind,
    AdminMediaOperationResponse,
)

logger = logging.getLogger(__name__)


def asset_items_from_records(
    records: Sequence[AdminMediaAssetRecord],
    *,
    system_policy: SystemMediaCleanupPolicy,
    effective_policy_by_owner: dict[UserId, MediaCleanupPolicy],
    claim_retry_seconds: DurationSeconds,
    now: datetime,
) -> list[AdminMediaAssetItem]:
    """Compose admin asset items with a backend-computed cleanup projection.

    ``effective_policy_by_owner`` is expected to be resolved once per distinct
    owner in the caller's page (see ``AdminMediaUseCase.list_assets``), same
    sampling pattern as ``orphan_asset_cleanup.py``. A missing owner entry
    (invalid user policy combination) is treated conservatively as BLOCKED,
    mirroring the scheduler's catch-and-skip behavior for invalid policies.
    """
    _ = system_policy  # kept for call-site symmetry with orphan_asset_cleanup.py's sampling contract
    items: list[AdminMediaAssetItem] = []
    for record in records:
        projection = _project_record(
            record,
            effective_policy_by_owner=effective_policy_by_owner,
            claim_retry_seconds=claim_retry_seconds,
            now=now,
        )
        items.append(
            AdminMediaAssetItem(
                **record.model_dump(),
                cleanup_status=projection.cleanup_status,
                cleanup_eligible_at=projection.cleanup_eligible_at,
                cleanup_retry_at=projection.cleanup_retry_at,
            )
        )
    return items


def _project_record(
    record: AdminMediaAssetRecord,
    *,
    effective_policy_by_owner: dict[UserId, MediaCleanupPolicy],
    claim_retry_seconds: DurationSeconds,
    now: datetime,
) -> AdminMediaCleanupProjection:
    needs_policy = record.state is not MediaAssetState.DELETING and record.unreferenced_since is not None
    if not needs_policy:
        return derive_admin_media_cleanup_projection(record, claim_retry_seconds=claim_retry_seconds, now=now)

    effective_policy = effective_policy_by_owner.get(record.owner_user_id)
    if effective_policy is None:
        logger.warning(
            "Ignoring invalid user media cleanup policy for admin cleanup projection, owner %s",
            record.owner_user_id,
        )
        return AdminMediaCleanupProjection(
            cleanup_status=AdminMediaCleanupStatus.BLOCKED,
            cleanup_eligible_at=None,
            cleanup_retry_at=None,
        )
    return derive_admin_media_cleanup_projection(
        record,
        effective_policy=effective_policy,
        claim_retry_seconds=claim_retry_seconds,
        now=now,
    )


def validate_operation_reason(dry_run: bool, reason: str | None) -> None:
    if dry_run or reason:
        return
    raise AppException(
        ValidationErrorCode.FIELD_REQUIRED,
        "reason is required for non-dry-run admin media operations",
    )


def dry_run_asset_item(
    asset_id: MediaAssetId,
    record: AdminMediaAssetRecord | None,
    kind: AdminMediaOperationKind,
) -> AdminMediaOperationItem:
    if record is None:
        return AdminMediaOperationItem(
            status=AdminMediaItemResultStatus.WOULD_SKIP,
            media_asset_id=asset_id,
            message="Asset not found in the current admin list window",
        )
    if kind is AdminMediaOperationKind.RETRY_DELETING:
        status = (
            AdminMediaItemResultStatus.WOULD_DELETE
            if record.state == MediaAssetState.DELETING
            else AdminMediaItemResultStatus.PROTECTED
        )
    else:
        deletable = record.state in {MediaAssetState.TEMPORARY, MediaAssetState.PERSISTENT} and (
            record.reference_status == AdminMediaReferenceStatus.UNREFERENCED
        )
        status = AdminMediaItemResultStatus.WOULD_DELETE if deletable else AdminMediaItemResultStatus.PROTECTED
    return AdminMediaOperationItem(
        status=status,
        media_asset_id=asset_id,
        owner_user_id=record.owner_user_id,
        size_bytes=record.stored_size_bytes,
    )


def build_asset_operation_response(
    *,
    kind: AdminMediaOperationKind,
    dry_run: bool,
    selected_ids: tuple[MediaAssetId, ...],
    claimed: list[AdminMediaClaimedAsset],
    deleted_media_asset_ids: set[MediaAssetId],
    storage_error_count: int,
) -> AdminMediaOperationResponse:
    claimed_by_asset = {item.media_asset_id: item for item in claimed}
    items: list[AdminMediaOperationItem] = []
    errors_remaining = storage_error_count
    for asset_id in selected_ids:
        claimed_item = claimed_by_asset.get(asset_id)
        if claimed_item is None:
            items.append(
                AdminMediaOperationItem(
                    status=AdminMediaItemResultStatus.PROTECTED,
                    media_asset_id=asset_id,
                    message="Asset was not eligible for this operation",
                )
            )
            continue
        if asset_id in deleted_media_asset_ids:
            items.append(
                AdminMediaOperationItem(
                    status=AdminMediaItemResultStatus.DELETED,
                    media_asset_id=asset_id,
                    owner_user_id=claimed_item.owner_user_id,
                )
            )
            continue
        status = AdminMediaItemResultStatus.FAILED if errors_remaining > 0 else AdminMediaItemResultStatus.SKIPPED
        errors_remaining = max(errors_remaining - 1, 0)
        items.append(
            AdminMediaOperationItem(
                status=status,
                media_asset_id=asset_id,
                owner_user_id=claimed_item.owner_user_id,
                message="Storage deletion or DB finalize failed",
            )
        )
    return operation_response(kind=kind, dry_run=dry_run, items=tuple(items))


def operation_response(
    *,
    kind: AdminMediaOperationKind,
    dry_run: bool,
    items: tuple[AdminMediaOperationItem, ...],
) -> AdminMediaOperationResponse:
    deleted_count = sum(1 for item in items if item.status == AdminMediaItemResultStatus.DELETED)
    failed_count = sum(1 for item in items if item.status == AdminMediaItemResultStatus.FAILED)
    skipped_count = sum(
        1
        for item in items
        if item.status
        in {
            AdminMediaItemResultStatus.SKIPPED,
            AdminMediaItemResultStatus.PROTECTED,
            AdminMediaItemResultStatus.WOULD_SKIP,
        }
    )
    total_size = sum(item.size_bytes or 0 for item in items)
    return AdminMediaOperationResponse(
        operation_id=uuid.uuid4(),
        operation_kind=kind,
        dry_run=dry_run,
        matched_count=len(items),
        deleted_count=deleted_count,
        skipped_count=skipped_count,
        failed_count=failed_count,
        total_size_bytes=total_size,
        items=items,
    )
