"""Unit tests for admin media orphan helper functions."""

from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime, timedelta

import pytest

from filomesa.domain.services.media_storage import BlobAttributes, MediaObjectInfo
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.usecase.media.admin_media_models import AdminMediaOrphanSort
from filomesa.usecase.media.admin_media_orphan_helpers import (
    is_orphan_candidate,
    orphan_item,
    owner_from_key,
    sort_orphans,
    storage_key_summary,
)


def _object(key: str, *, last_modified: datetime | None = None, size_bytes: int = 10) -> MediaObjectInfo:
    return MediaObjectInfo(
        key=MediaObjectKey(key),
        size_bytes=size_bytes,
        last_modified=last_modified or datetime(2026, 1, 1, tzinfo=UTC),
        content_type="image/jpeg",
        attributes=BlobAttributes(original_filename="image.jpg"),
    )


@pytest.mark.parametrize(
    "key",
    [
        "other/owner/messages/message/file.jpg",
        "media/owner",
        "media/owner/pending/file.jpg",
        "media/owner/not-a-uuid/file.jpg",
        "media/owner/not-a-uuid/variant/file.jpg",
    ],
)
def test_is_orphan_candidate_rejects_non_candidate_keys(key: str) -> None:
    cutoff = datetime(2026, 1, 2, tzinfo=UTC)

    assert is_orphan_candidate(_object(key), cutoff) is False


def test_is_orphan_candidate_rejects_objects_newer_than_cutoff() -> None:
    owner_id = uuid.uuid4()
    cutoff = datetime(2026, 1, 2, tzinfo=UTC)
    obj = _object(f"media/{owner_id}/messages/message-id/file.jpg", last_modified=cutoff + timedelta(seconds=1))

    assert is_orphan_candidate(obj, cutoff) is False


def test_is_orphan_candidate_accepts_message_generated_and_uuid_legacy_keys() -> None:
    owner_id = uuid.uuid4()
    asset_id = uuid.uuid4()
    cutoff = datetime(2026, 1, 2, tzinfo=UTC)

    assert is_orphan_candidate(_object(f"media/{owner_id}/messages/message-id/file.jpg"), cutoff) is True
    assert is_orphan_candidate(_object(f"media/{owner_id}/generated/run-id/file.jpg"), cutoff) is True
    assert is_orphan_candidate(_object(f"media/{owner_id}/{asset_id}/file.jpg"), cutoff) is True


def test_storage_key_summary_redacts_key_with_digest_prefix_and_suffix() -> None:
    key = "media/owner/messages/message-id/original-file-name.jpg"

    summary = storage_key_summary(key)

    assert summary.storage_key_digest == hashlib.sha256(key.encode()).hexdigest()
    assert summary.key_prefix == key[:16]
    assert summary.key_suffix == key[-16:]


@pytest.mark.parametrize(
    "key, expected_owner",
    [
        ("other/not-media/messages/message/file.jpg", None),
        ("media/not-a-uuid/messages/message/file.jpg", None),
    ],
)
def test_owner_from_key_returns_none_for_missing_or_invalid_owner(key: str, expected_owner: None) -> None:
    assert owner_from_key(MediaObjectKey(key)) is expected_owner


def test_owner_from_key_returns_uuid_owner_segment() -> None:
    owner_id = uuid.uuid4()

    assert owner_from_key(MediaObjectKey(f"media/{owner_id}/messages/message/file.jpg")) == owner_id


def test_sort_orphans_supports_all_sort_orders() -> None:
    old_small = orphan_item(_object(f"media/{uuid.uuid4()}/messages/old-small/file.jpg", size_bytes=10))
    old_large = orphan_item(_object(f"media/{uuid.uuid4()}/messages/old-large/file.jpg", size_bytes=30))
    new_medium = orphan_item(
        _object(
            f"media/{uuid.uuid4()}/messages/new-medium/file.jpg",
            last_modified=datetime(2026, 1, 3, tzinfo=UTC),
            size_bytes=20,
        )
    )
    items = [old_small, new_medium, old_large]

    assert sort_orphans(items, AdminMediaOrphanSort.LAST_MODIFIED_ASC) == [old_small, old_large, new_medium]
    assert sort_orphans(items, AdminMediaOrphanSort.LAST_MODIFIED_DESC) == [new_medium, old_small, old_large]
    assert sort_orphans(items, AdminMediaOrphanSort.SIZE_ASC) == [old_small, new_medium, old_large]
    assert sort_orphans(items, AdminMediaOrphanSort.SIZE_DESC) == [old_large, new_medium, old_small]
