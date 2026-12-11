"""Shared claim/delete primitive and immediate post-commit orphan cleanup fast path.

``claim_and_delete_orphan_assets`` is the single atomic claim primitive used by
both the scheduled ``CleanupOrphanedMediaAssetsUseCase`` (see
``orphan_asset_cleanup.py``) and ``TargetedOrphanCleanupUseCase`` below, so a
TOCTOU re-reference race is closed identically on both paths.
"""

from __future__ import annotations

from pydantic import Field

from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.identifiers import MediaAssetId
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse
from filomesa.usecase.media.delete_helper import delete_claimed_assets_storage_and_db_uow_entered


async def claim_and_delete_orphan_assets(
    uow: UnitOfWorkInterface,
    storage: MediaStorageInterface,
    media_asset_ids: list[MediaAssetId],
) -> tuple[int, int]:
    """Claim eligible orphan asset ids and delete their storage/DB rows.

    Shared by the scheduled cleanup pass and the immediate post-commit fast path,
    so both go through the same atomic claim primitive and delete helper. The
    caller must have already entered ``uow`` (``async with uow:``); this function
    never enters or exits it, so it composes safely with a caller that reuses an
    already-open unit of work after its own commit. Returns (deleted_count, error_count).
    """
    if not media_asset_ids:
        return 0, 0
    admission_now = await uow.media_asset_cleanup.get_db_now()
    claimed = await uow.media_asset_cleanup.claim_orphan_assets(
        media_asset_ids,
        admission_now=admission_now,
    )
    await uow.commit()
    if not claimed:
        return 0, 0
    # lint: primitive-type-exempt - typed MediaAssetId list returned by cleanup helper
    deleted_ids, error_count = await delete_claimed_assets_storage_and_db_uow_entered(uow, storage, claimed)
    return len(deleted_ids), error_count


class TargetedOrphanCleanupUseCaseRequest(UseCaseRequest):
    """Request to immediately attempt cleanup of specific known-orphaned assets.

    Used only as the post-commit fast path for assets whose effective policy was
    already evaluated as immediate by the caller. Failures are recovered by the
    scheduled CleanupOrphanedMediaAssetsUseCase via stale-claim retry.
    """

    media_asset_ids: tuple[MediaAssetId, ...] = Field(default=())


class TargetedOrphanCleanupUseCaseResult(UseCaseResponse):
    """Result of one targeted orphan asset cleanup attempt."""

    claimed_count: int
    deleted_count: int
    error_count: int


class TargetedOrphanCleanupUseCase:
    """Immediately claim and delete specific media assets via the shared claim primitive.

    This is the only production path for immediate post-delete-commit cleanup; it
    reuses the same conditional claim and delete_claimed_assets_storage_and_db_with_ids
    helper as the scheduled job so a TOCTOU re-reference race is closed identically
    on both paths.

    The caller must have already entered ``uow`` (``async with uow:``) before
    calling ``execute``; this use case never enters or exits it. Production calls
    this from inside the message/session/branch delete transaction's own
    already-open unit of work, after that transaction's commit, so it must not
    re-enter it.
    """

    def __init__(self, uow: UnitOfWorkInterface, storage: MediaStorageInterface) -> None:
        self._uow = uow
        self._storage = storage

    async def execute(self, request: TargetedOrphanCleanupUseCaseRequest) -> TargetedOrphanCleanupUseCaseResult:
        deleted_count, error_count = await claim_and_delete_orphan_assets(
            self._uow, self._storage, list(request.media_asset_ids)
        )
        return TargetedOrphanCleanupUseCaseResult(
            claimed_count=len(request.media_asset_ids),
            deleted_count=deleted_count,
            error_count=error_count,
        )
