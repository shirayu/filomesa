"""Literal-table tests for AdminMediaCleanupStatus derivation.

Expected statuses are written literally per row (not computed via the
production admission-check chain), so this test is an independent oracle for
``derive_admin_media_cleanup_projection``.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.media_asset_cleanup_repository import (
    AdminMediaAssetRecord,
    AdminMediaCleanupStatus,
    AdminMediaReferenceStatus,
)
from filomesa.domain.value_objects.media_asset import MediaAssetState, MediaPurpose
from filomesa.domain.value_objects.media_cleanup_policy import MediaCleanupMode, MediaCleanupPolicy
from filomesa.usecase.media.admin_media_cleanup_status import derive_admin_media_cleanup_projection

NOW = datetime(2026, 1, 1, tzinfo=UTC)
CLAIM_RETRY_SECONDS = 900


def _record(
    *,
    state: MediaAssetState,
    unreferenced_since: datetime | None,
    orphan_cleanup_claimed_at: datetime | None = None,
) -> AdminMediaAssetRecord:
    return AdminMediaAssetRecord(
        media_asset_id=uuid.uuid4(),
        owner_user_id=uuid.uuid4(),
        state=state,
        purpose=MediaPurpose.VISION,
        reference_status=AdminMediaReferenceStatus.UNREFERENCED,
        original_filename="a.jpg",
        source_size_bytes=1,
        stored_size_bytes=1,
        variants_count=1,
        referenced_session_count=0,
        created_at=NOW - timedelta(days=1),
        expires_at=None,
        unreferenced_since=unreferenced_since,
        orphan_cleanup_claimed_at=orphan_cleanup_claimed_at,
    )


def test_deleting_state_with_orphan_claim_reports_retry_at() -> None:
    claimed_at = NOW - timedelta(seconds=100)
    record = _record(state=MediaAssetState.DELETING, unreferenced_since=None, orphan_cleanup_claimed_at=claimed_at)

    projection = derive_admin_media_cleanup_projection(record, claim_retry_seconds=CLAIM_RETRY_SECONDS, now=NOW)

    assert projection.cleanup_status is AdminMediaCleanupStatus.DELETING
    assert projection.cleanup_eligible_at is None
    assert projection.cleanup_retry_at == claimed_at + timedelta(seconds=CLAIM_RETRY_SECONDS)


def test_deleting_state_without_orphan_claim_has_no_retry_at() -> None:
    record = _record(state=MediaAssetState.DELETING, unreferenced_since=None, orphan_cleanup_claimed_at=None)

    projection = derive_admin_media_cleanup_projection(record, claim_retry_seconds=CLAIM_RETRY_SECONDS, now=NOW)

    assert projection.cleanup_status is AdminMediaCleanupStatus.DELETING
    assert projection.cleanup_retry_at is None


def test_unreferenced_since_none_is_not_scheduled() -> None:
    record = _record(state=MediaAssetState.PERSISTENT, unreferenced_since=None)

    projection = derive_admin_media_cleanup_projection(record, claim_retry_seconds=CLAIM_RETRY_SECONDS, now=NOW)

    assert projection.cleanup_status is AdminMediaCleanupStatus.NOT_SCHEDULED
    assert projection.cleanup_eligible_at is None
    assert projection.cleanup_retry_at is None


def test_temporary_state_with_no_unreferenced_since_is_not_scheduled() -> None:
    record = _record(state=MediaAssetState.TEMPORARY, unreferenced_since=None)

    projection = derive_admin_media_cleanup_projection(record, claim_retry_seconds=CLAIM_RETRY_SECONDS, now=NOW)

    assert projection.cleanup_status is AdminMediaCleanupStatus.NOT_SCHEDULED


def test_effective_never_is_blocked() -> None:
    unreferenced_since = NOW - timedelta(hours=1)
    record = _record(state=MediaAssetState.PERSISTENT, unreferenced_since=unreferenced_since)
    policy = MediaCleanupPolicy(mode=MediaCleanupMode.NEVER)

    projection = derive_admin_media_cleanup_projection(
        record, effective_policy=policy, claim_retry_seconds=CLAIM_RETRY_SECONDS, now=NOW
    )

    assert projection.cleanup_status is AdminMediaCleanupStatus.BLOCKED
    assert projection.cleanup_eligible_at is None
    assert projection.cleanup_retry_at is None


def test_effective_delayed_before_boundary_is_waiting() -> None:
    unreferenced_since = NOW - timedelta(seconds=100)
    record = _record(state=MediaAssetState.PERSISTENT, unreferenced_since=unreferenced_since)
    policy = MediaCleanupPolicy(mode=MediaCleanupMode.DELAYED, delayed_seconds=200)

    projection = derive_admin_media_cleanup_projection(
        record, effective_policy=policy, claim_retry_seconds=CLAIM_RETRY_SECONDS, now=NOW
    )

    assert projection.cleanup_status is AdminMediaCleanupStatus.WAITING
    assert projection.cleanup_eligible_at == unreferenced_since + timedelta(seconds=200)
    assert projection.cleanup_retry_at is None


def test_effective_delayed_exactly_at_boundary_is_eligible() -> None:
    unreferenced_since = NOW - timedelta(seconds=200)
    record = _record(state=MediaAssetState.PERSISTENT, unreferenced_since=unreferenced_since)
    policy = MediaCleanupPolicy(mode=MediaCleanupMode.DELAYED, delayed_seconds=200)

    projection = derive_admin_media_cleanup_projection(
        record, effective_policy=policy, claim_retry_seconds=CLAIM_RETRY_SECONDS, now=NOW
    )

    assert projection.cleanup_status is AdminMediaCleanupStatus.ELIGIBLE
    assert projection.cleanup_eligible_at == NOW


def test_effective_delayed_after_boundary_is_eligible() -> None:
    unreferenced_since = NOW - timedelta(seconds=500)
    record = _record(state=MediaAssetState.PERSISTENT, unreferenced_since=unreferenced_since)
    policy = MediaCleanupPolicy(mode=MediaCleanupMode.DELAYED, delayed_seconds=200)

    projection = derive_admin_media_cleanup_projection(
        record, effective_policy=policy, claim_retry_seconds=CLAIM_RETRY_SECONDS, now=NOW
    )

    assert projection.cleanup_status is AdminMediaCleanupStatus.ELIGIBLE
    assert projection.cleanup_eligible_at == unreferenced_since + timedelta(seconds=200)


def test_effective_immediate_is_eligible_at_unreferenced_since() -> None:
    unreferenced_since = NOW - timedelta(seconds=5)
    record = _record(state=MediaAssetState.PERSISTENT, unreferenced_since=unreferenced_since)
    policy = MediaCleanupPolicy(mode=MediaCleanupMode.IMMEDIATE)

    projection = derive_admin_media_cleanup_projection(
        record, effective_policy=policy, claim_retry_seconds=CLAIM_RETRY_SECONDS, now=NOW
    )

    assert projection.cleanup_status is AdminMediaCleanupStatus.ELIGIBLE
    assert projection.cleanup_eligible_at == unreferenced_since


def test_missing_effective_policy_for_persistent_unreferenced_asset_raises() -> None:
    record = _record(state=MediaAssetState.PERSISTENT, unreferenced_since=NOW - timedelta(seconds=5))

    with pytest.raises(AppException, match="effective_policy is required"):
        derive_admin_media_cleanup_projection(record, claim_retry_seconds=CLAIM_RETRY_SECONDS, now=NOW)
