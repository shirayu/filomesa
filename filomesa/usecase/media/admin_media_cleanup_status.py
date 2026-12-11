"""Derive AdminMediaCleanupStatus and cleanup timestamps for admin observability.

Mirrors the admission semantics owned by
``filomesa.usecase.media.orphan_asset_cleanup._is_admitted_now``, but this
module only computes a read-only status/timestamp projection for the admin
asset list; it never claims or deletes anything.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.media_asset_cleanup_repository import (
    AdminMediaAssetRecord,
    AdminMediaCleanupStatus,
)
from filomesa.domain.value_objects.identifiers import DurationSeconds
from filomesa.domain.value_objects.media_asset import MediaAssetState
from filomesa.domain.value_objects.media_cleanup_policy import MediaCleanupMode, MediaCleanupPolicy


class AdminMediaCleanupProjection:
    """Computed cleanup status and timestamps for one admin asset record."""

    def __init__(
        self,
        *,
        cleanup_status: AdminMediaCleanupStatus,
        cleanup_eligible_at: datetime | None,
        cleanup_retry_at: datetime | None,
    ) -> None:
        self.cleanup_status = cleanup_status
        self.cleanup_eligible_at = cleanup_eligible_at
        self.cleanup_retry_at = cleanup_retry_at


def derive_admin_media_cleanup_projection(
    record: AdminMediaAssetRecord,
    *,
    effective_policy: MediaCleanupPolicy | None = None,
    claim_retry_seconds: DurationSeconds,
    now: datetime,
) -> AdminMediaCleanupProjection:
    """Compute the admin cleanup status/timestamps for one asset record.

    The caller must pass ``effective_policy`` for a PERSISTENT asset with
    ``unreferenced_since`` set (the only branch that consumes it); for a
    DELETING asset or an asset with no ``unreferenced_since``, policy is
    irrelevant and ``effective_policy`` may be omitted.
    """
    if record.state is MediaAssetState.DELETING:
        retry_at = (
            record.orphan_cleanup_claimed_at + timedelta(seconds=claim_retry_seconds)
            if record.orphan_cleanup_claimed_at is not None
            else None
        )
        return AdminMediaCleanupProjection(
            cleanup_status=AdminMediaCleanupStatus.DELETING,
            cleanup_eligible_at=None,
            cleanup_retry_at=retry_at,
        )

    if record.unreferenced_since is None:
        return AdminMediaCleanupProjection(
            cleanup_status=AdminMediaCleanupStatus.NOT_SCHEDULED,
            cleanup_eligible_at=None,
            cleanup_retry_at=None,
        )

    if effective_policy is None:
        raise AppException(
            ServerErrorCode.INTERNAL_ERROR,
            "effective_policy is required for a PERSISTENT asset with unreferenced_since set",
        )

    if effective_policy.mode is MediaCleanupMode.NEVER:
        return AdminMediaCleanupProjection(
            cleanup_status=AdminMediaCleanupStatus.BLOCKED,
            cleanup_eligible_at=None,
            cleanup_retry_at=None,
        )

    if effective_policy.mode is MediaCleanupMode.IMMEDIATE:
        eligible_at = record.unreferenced_since
    else:
        delayed_seconds = effective_policy.delayed_seconds or 0
        eligible_at = record.unreferenced_since + timedelta(seconds=delayed_seconds)

    status = AdminMediaCleanupStatus.ELIGIBLE if eligible_at <= now else AdminMediaCleanupStatus.WAITING
    return AdminMediaCleanupProjection(
        cleanup_status=status,
        cleanup_eligible_at=eligible_at,
        cleanup_retry_at=None,
    )
