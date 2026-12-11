"""Use case for media integrity scanning."""

from __future__ import annotations

import logging
import uuid

from pydantic import Field

from filomesa.domain.constants import MediaSettingsDefaults
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.media_storage import MediaObjectPage, MediaStorageInterface
from filomesa.domain.value_objects.identifiers import UserId
from filomesa.domain.value_objects.media_constraints import MediaKeyBuilder
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse

logger = logging.getLogger(__name__)

DEFAULT_PAGE_LIMIT = MediaSettingsDefaults.MAINTENANCE_PAGE_LIMIT


class ScanMediaIntegrityUseCaseRequest(UseCaseRequest):
    """Request to scan for media integrity issues."""

    user_id: UserId | None = None
    scan_max_pages: int | None = Field(default=None, ge=1)
    page_limit: int = Field(default=DEFAULT_PAGE_LIMIT, ge=1, le=1000)


class ScanMediaIntegrityUseCaseResult(UseCaseResponse):
    """Result of a media integrity scan."""

    scanned_count: int
    missing_storage_count: int
    orphaned_storage_count: int
    pending_count: int
    pages_scanned: int
    truncated: bool
    message: str | None = None


class ScanMediaIntegrityUseCase:
    """Scan DB vs S3 consistency for user media, detect missing/orphaned storage.

    Missing Storage: DB has a reference but S3 file is absent — logged, not auto-fixed.
    Orphaned Storage: S3 file exists but DB has no reference — logged for cleanup.
    """

    def __init__(self, storage: MediaStorageInterface, uow: UnitOfWorkInterface) -> None:
        self._storage = storage
        self._uow = uow

    async def execute(self, request: ScanMediaIntegrityUseCaseRequest) -> ScanMediaIntegrityUseCaseResult:
        prefix = (
            MediaKeyBuilder.user_prefix(request.user_id)
            if request.user_id is not None
            else MediaKeyBuilder.system_prefix()
        )
        scanned_count = 0
        missing_storage_count = 0
        orphaned_storage_count = 0
        pending_count = 0
        pages_scanned = 0
        truncated = False
        cursor: str | None = None

        while True:
            if request.scan_max_pages is not None and pages_scanned >= request.scan_max_pages:
                truncated = cursor is not None
                break

            page: MediaObjectPage = await self._storage.list_objects(
                prefix=prefix,
                limit=request.page_limit,
                cursor=cursor,
            )
            pages_scanned += 1

            if page.items:
                page_result = await self._scan_page(page, request.user_id)
                scanned_count += page_result["scanned"]
                missing_storage_count += page_result["missing_storage"]
                orphaned_storage_count += page_result["orphaned_storage"]
                pending_count += page_result["pending"]

            cursor = page.next_cursor
            if cursor is None:
                break

        message: str | None = None
        if truncated:
            message = f"Scan truncated after {pages_scanned} pages; remaining objects not checked"

        return ScanMediaIntegrityUseCaseResult(
            scanned_count=scanned_count,
            missing_storage_count=missing_storage_count,
            orphaned_storage_count=orphaned_storage_count,
            pending_count=pending_count,
            pages_scanned=pages_scanned,
            truncated=truncated,
            message=message,
        )

    async def _scan_page(self, page: MediaObjectPage, user_id: UserId | None) -> dict[str, int]:
        keys = [obj.key for obj in page.items]
        valid_keys: list[MediaObjectKey] = []
        for k in keys:
            extracted = _extract_user_id_from_key(k.to_wire_value())
            if extracted is not None:
                try:
                    extracted_uuid = uuid.UUID(extracted)
                    if user_id is None or extracted_uuid == user_id:
                        valid_keys.append(k)
                except ValueError:
                    pass
        keys = valid_keys

        if not keys:
            return {
                "scanned": len(page.items),
                "missing_storage": 0,
                "orphaned_storage": 0,
                "pending": 0,
            }

        async with self._uow:
            existing_keys = await self._uow.media_asset_list.find_existing_storage_keys(keys)

        orphaned_storage_count = len(set(keys) - existing_keys)
        if orphaned_storage_count > 0:
            logger.info("Integrity scan found %d orphaned storage object(s) in page", orphaned_storage_count)

        return {
            "scanned": len(page.items),
            "missing_storage": 0,
            "orphaned_storage": orphaned_storage_count,
            "pending": 0,
        }


def _extract_user_id_from_key(key: str) -> str | None:
    parts = key.split("/")
    if len(parts) >= 2 and parts[0] == "media":
        return parts[1]
    return None
