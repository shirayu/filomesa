"""Orphaned storage helpers for admin media use cases."""

from __future__ import annotations

import hashlib
import uuid
from datetime import UTC, datetime

from filomesa.domain.services.media_storage import MediaObjectInfo
from filomesa.domain.value_objects.identifiers import OrphanCandidateId, UserId
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.usecase.media.admin_media_models import (
    AdminMediaItemResultStatus,
    AdminMediaOperationItem,
    AdminMediaOrphanItem,
    AdminMediaOrphanSort,
    AdminMediaStorageKeySummary,
)


def is_orphan_candidate(obj: MediaObjectInfo, cutoff: datetime) -> bool:
    last_modified = obj.last_modified if obj.last_modified.tzinfo is not None else obj.last_modified.replace(tzinfo=UTC)
    if last_modified > cutoff:
        return False
    parts = obj.key.to_wire_value().split("/")
    if len(parts) < 3 or parts[0] != "media":
        return False
    if parts[2] in {"messages", "generated"}:
        return True
    if parts[2] == "pending":
        return False
    if len(parts) != 4:
        return False
    try:
        uuid.UUID(parts[2])
    except ValueError:
        return False
    return True


def orphan_item(obj: MediaObjectInfo) -> AdminMediaOrphanItem:
    key = obj.key.to_wire_value()
    owner_user_id: UserId | None = owner_from_key(obj.key)
    item = AdminMediaOrphanItem(
        orphan_candidate_id=orphan_candidate_id(obj),
        storage_key=storage_key_summary(key),
        owner_user_id=owner_user_id,
        size_bytes=obj.size_bytes,
        last_modified=obj.last_modified,
    )
    item.attach_object_key(obj.key)
    return item


def orphan_candidate_id(obj: MediaObjectInfo) -> OrphanCandidateId:
    raw = f"{obj.key.to_wire_value()}|{obj.size_bytes}|{obj.last_modified.isoformat()}".encode()
    return hashlib.sha256(raw).hexdigest()


def storage_key_summary(key: str) -> AdminMediaStorageKeySummary:
    digest = hashlib.sha256(key.encode()).hexdigest()
    return AdminMediaStorageKeySummary(
        storage_key_digest=digest,
        key_prefix=key[:16],
        key_suffix=key[-16:],
    )


def owner_from_key(key: MediaObjectKey) -> UserId | None:
    parts = key.to_wire_value().split("/")
    if len(parts) < 2 or parts[0] != "media":
        return None
    try:
        return uuid.UUID(parts[1])
    except ValueError:
        return None


def sort_orphans(items: list[AdminMediaOrphanItem], sort: AdminMediaOrphanSort) -> list[AdminMediaOrphanItem]:
    if sort is AdminMediaOrphanSort.LAST_MODIFIED_ASC:
        return sorted(items, key=lambda item: item.last_modified)
    if sort is AdminMediaOrphanSort.SIZE_DESC:
        return sorted(items, key=lambda item: item.size_bytes, reverse=True)
    if sort is AdminMediaOrphanSort.SIZE_ASC:
        return sorted(items, key=lambda item: item.size_bytes)
    return sorted(items, key=lambda item: item.last_modified, reverse=True)


def key_from_orphan_summary(candidate: AdminMediaOrphanItem) -> MediaObjectKey | None:
    return candidate.object_key()


def orphan_operation_item(
    candidate: AdminMediaOrphanItem,
    status: AdminMediaItemResultStatus,
    message: str | None,
) -> AdminMediaOperationItem:
    return AdminMediaOperationItem(
        status=status,
        orphan_candidate_id=candidate.orphan_candidate_id,
        owner_user_id=candidate.owner_user_id,
        storage_key=candidate.storage_key,
        size_bytes=candidate.size_bytes,
        message=message,
    )
