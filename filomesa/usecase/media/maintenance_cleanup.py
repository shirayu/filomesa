"""Use case for automatic cleanup of expired pending media storage objects."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta

from pydantic import Field

from filomesa.domain.constants import MediaSettingsDefaults
from filomesa.domain.services.media_storage import MediaObjectInfo, MediaObjectPage, MediaStorageInterface
from filomesa.domain.value_objects.identifiers import DurationSeconds, UserId
from filomesa.domain.value_objects.media_constraints import MediaKeyBuilder
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse

logger = logging.getLogger(__name__)

DEFAULT_PENDING_RETENTION_SECONDS = MediaSettingsDefaults.PENDING_RETENTION_SECONDS
DEFAULT_PAGE_LIMIT = MediaSettingsDefaults.MAINTENANCE_PAGE_LIMIT


class CleanupExpiredPendingMediaUseCaseRequest(UseCaseRequest):
    """Request to clean up expired pending media."""

    user_id: UserId | None = None
    pending_retention_seconds: DurationSeconds = Field(default=DEFAULT_PENDING_RETENTION_SECONDS, ge=1)
    page_limit: int = Field(default=DEFAULT_PAGE_LIMIT, ge=1, le=1000)


class CleanupExpiredPendingMediaUseCaseResult(UseCaseResponse):
    """Result of expired pending media cleanup."""

    deleted_count: int
    error_count: int
    expired_pending_count: int
    pages_processed: int


class CleanupExpiredPendingMediaUseCase:
    """Delete expired pending media objects across all users or for a specific user.

    Only objects under pending/ with last_modified older than pending_retention_seconds
    are deleted.
    """

    def __init__(self, storage: MediaStorageInterface) -> None:
        self._storage = storage

    async def execute(
        self, request: CleanupExpiredPendingMediaUseCaseRequest
    ) -> CleanupExpiredPendingMediaUseCaseResult:
        prefix = (
            MediaKeyBuilder.user_prefix(request.user_id)
            if request.user_id is not None
            else MediaKeyBuilder.system_prefix()
        )
        cutoff = datetime.now(UTC) - timedelta(seconds=request.pending_retention_seconds)

        deleted_count = 0
        error_count = 0
        expired_pending_count = 0
        pages_processed = 0
        cursor: str | None = None

        while True:
            page: MediaObjectPage = await self._storage.list_objects(
                prefix=prefix,
                limit=request.page_limit,
                cursor=cursor,
            )
            pages_processed += 1

            for obj in page.items:
                if not _is_expired_pending(obj, request.user_id, cutoff):
                    continue
                expired_pending_count += 1
                try:
                    await self._storage.delete(obj.key)
                    deleted_count += 1
                    logger.info("Deleted expired pending object: %s", obj.key.to_wire_value())
                except Exception:
                    error_count += 1
                    logger.exception("Failed to delete expired pending object: %s", obj.key.to_wire_value())

            cursor = page.next_cursor
            if cursor is None:
                break

        return CleanupExpiredPendingMediaUseCaseResult(
            deleted_count=deleted_count,
            error_count=error_count,
            expired_pending_count=expired_pending_count,
            pages_processed=pages_processed,
        )


def _is_expired_pending(obj: MediaObjectInfo, user_id: UserId | None, cutoff: datetime) -> bool:
    parts = obj.key.split("/")
    if len(parts) < 3 or parts[2] != "pending":
        return False
    if user_id is not None and (len(parts) < 2 or parts[1] != str(user_id)):
        return False
    last_modified_utc = (
        obj.last_modified if obj.last_modified.tzinfo is not None else obj.last_modified.replace(tzinfo=UTC)
    )
    return last_modified_utc <= cutoff
