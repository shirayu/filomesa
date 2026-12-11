"""Storage-scan orchestration for admin orphaned-storage listing/deletion.

Split out of `admin_media.py` to keep that file under the backend line-count
policy; this module owns the stateful storage-page scan and delete-candidate
resolution used exclusively by `AdminMediaUseCase.list_orphans`/`delete_orphans`.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.media_storage import MediaObjectPage, MediaStorageInterface
from filomesa.domain.value_objects.identifiers import DurationSeconds, OrphanCandidateId
from filomesa.domain.value_objects.media_constraints import MediaKeyBuilder
from filomesa.usecase.media.admin_media_models import (
    AdminMediaItemResultStatus,
    AdminMediaOperationItem,
    AdminMediaOperationKind,
    AdminMediaOperationResponse,
    AdminMediaOrphanItem,
    AdminMediaOrphanSort,
)
from filomesa.usecase.media.admin_media_orphan_helpers import (
    is_orphan_candidate,
    key_from_orphan_summary,
    orphan_item,
    orphan_operation_item,
    sort_orphans,
)
from filomesa.usecase.media.admin_media_result_helpers import operation_response


async def scan_orphan_candidates(
    uow: UnitOfWorkInterface,
    storage: MediaStorageInterface,
    *,
    older_than_seconds: DurationSeconds,
    limit: int,
    cursor: str | None,
    sort: AdminMediaOrphanSort,
    scan_max_pages: int,
    target_candidate_tokens: set[str] | None,
    page_limit: int,
) -> tuple[list[AdminMediaOrphanItem], str | None, int, bool]:
    cutoff = datetime.now(UTC) - timedelta(seconds=older_than_seconds)
    storage_cursor = cursor
    scanned_count = 0
    pages_scanned = 0
    candidates: list[AdminMediaOrphanItem] = []
    while pages_scanned < scan_max_pages and len(candidates) < limit:
        page: MediaObjectPage = await storage.list_objects(
            prefix=MediaKeyBuilder.system_prefix(),
            limit=page_limit,
            cursor=storage_cursor,
        )
        pages_scanned += 1
        scanned_count += len(page.items)
        candidates.extend(await _orphan_candidates_from_page(uow, page, cutoff, target_candidate_tokens))
        storage_cursor = page.next_cursor
        if storage_cursor is None:
            break
    candidates = sort_orphans(candidates, sort)[:limit]
    truncated = storage_cursor is not None
    return candidates, storage_cursor, scanned_count, truncated


async def _orphan_candidates_from_page(
    uow: UnitOfWorkInterface,
    page: MediaObjectPage,
    cutoff: datetime,
    target_candidate_tokens: set[str] | None,
) -> list[AdminMediaOrphanItem]:
    eligible = [obj for obj in page.items if is_orphan_candidate(obj, cutoff)]
    if not eligible:
        return []
    async with uow:
        referenced = await uow.media_asset_list.find_existing_storage_keys([obj.key for obj in eligible])
    candidates: list[AdminMediaOrphanItem] = []
    for obj in eligible:
        if obj.key in referenced:
            continue
        item = orphan_item(obj)
        if target_candidate_tokens is None or item.orphan_candidate_id in target_candidate_tokens:
            candidates.append(item)
    return candidates


async def delete_orphan_candidates(
    storage: MediaStorageInterface,
    selected_candidate_ids: tuple[OrphanCandidateId, ...],
    candidates: list[AdminMediaOrphanItem],
) -> AdminMediaOperationResponse:
    candidate_by_token: dict[OrphanCandidateId, AdminMediaOrphanItem] = {
        candidate.orphan_candidate_id: candidate for candidate in candidates
    }
    items: list[AdminMediaOperationItem] = []
    for candidate_id in selected_candidate_ids:
        candidate = candidate_by_token.get(candidate_id)
        if candidate is None:
            items.append(
                AdminMediaOperationItem(
                    status=AdminMediaItemResultStatus.FAILED,
                    orphan_candidate_id=candidate_id,
                    message="Candidate was not found in the requested scan window",
                )
            )
            continue
        key = key_from_orphan_summary(candidate)
        if key is None:
            items.append(orphan_operation_item(candidate, AdminMediaItemResultStatus.FAILED, "Candidate expired"))
            continue
        try:
            await storage.delete(key)
            items.append(orphan_operation_item(candidate, AdminMediaItemResultStatus.DELETED, None))
        except Exception:
            items.append(orphan_operation_item(candidate, AdminMediaItemResultStatus.FAILED, "Storage delete failed"))
    return operation_response(
        kind=AdminMediaOperationKind.DELETE_ORPHANED_STORAGE,
        dry_run=False,
        items=tuple(items),
    )


def orphan_dry_run_items(
    selected_candidate_ids: tuple[OrphanCandidateId, ...],
    candidates: list[AdminMediaOrphanItem],
) -> tuple[AdminMediaOperationItem, ...]:
    candidate_by_token: dict[OrphanCandidateId, AdminMediaOrphanItem] = {
        candidate.orphan_candidate_id: candidate for candidate in candidates
    }
    items: list[AdminMediaOperationItem] = []
    for candidate_id in selected_candidate_ids:
        item = candidate_by_token.get(candidate_id)
        if item is None:
            items.append(
                AdminMediaOperationItem(
                    status=AdminMediaItemResultStatus.WOULD_SKIP,
                    orphan_candidate_id=candidate_id,
                    message="Candidate was not found in the requested scan window",
                )
            )
            continue
        items.append(
            AdminMediaOperationItem(
                status=AdminMediaItemResultStatus.WOULD_DELETE,
                orphan_candidate_id=item.orphan_candidate_id,
                owner_user_id=item.owner_user_id,
                storage_key=item.storage_key,
                size_bytes=item.size_bytes,
            )
        )
    return tuple(items)
