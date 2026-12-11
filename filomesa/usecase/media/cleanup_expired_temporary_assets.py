"""Use case: DB-driven cleanup of expired temporary media assets."""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from pydantic import Field

from filomesa.domain.constants import MediaSettingsDefaults
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.identifiers import MediaAssetId
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse

logger = logging.getLogger(__name__)

DEFAULT_BATCH_SIZE = MediaSettingsDefaults.TEMPORARY_ASSET_CLEANUP_BATCH_SIZE


class CleanupExpiredTemporaryAssetsUseCaseRequest(UseCaseRequest):
    """Request to clean up expired temporary media assets from the DB."""

    batch_size: int = Field(default=DEFAULT_BATCH_SIZE, ge=1)


class CleanupExpiredTemporaryAssetsUseCaseResult(UseCaseResponse):
    """Result of expired temporary asset cleanup."""

    claimed_count: int
    deleted_count: int
    error_count: int


class CleanupExpiredTemporaryAssetsUseCase:
    """Delete expired temporary media assets using the DB as the source of truth.

    Algorithm (per run):
      1. Open a short DB transaction and claim up to batch_size temporary assets
         whose expires_at <= now() by transitioning them to state=deleting.
         Uses SELECT ... FOR UPDATE SKIP LOCKED to avoid contention with concurrent
         upload transactions.
      2. Commit the claim transaction immediately so other processes can see the
         state change.
      3. For each claimed asset, delete its storage prefix best-effort.
      4. Remove the DB rows for successfully-processed assets in a second transaction.
         Assets whose storage deletion failed remain in deleting state for retry.
    """

    def __init__(
        self,
        uow: UnitOfWorkInterface,
        storage: MediaStorageInterface,
    ) -> None:
        self._uow = uow
        self._storage = storage

    async def execute(
        self,
        request: CleanupExpiredTemporaryAssetsUseCaseRequest,
    ) -> CleanupExpiredTemporaryAssetsUseCaseResult:
        now = datetime.now(UTC)

        # Step 1 & 2: Claim expired temporary assets inside a committed transaction
        claimed: list[tuple[MediaAssetId, list[MediaObjectKey]]] = []
        async with self._uow:
            claimed = await self._uow.media_asset_cleanup.claim_expired_temporary_batch(
                cutoff=now,
                batch_size=request.batch_size,
            )
            await self._uow.commit()

        if not claimed:
            return CleanupExpiredTemporaryAssetsUseCaseResult(
                claimed_count=0,
                deleted_count=0,
                error_count=0,
            )

        logger.info("Claimed %d expired temporary assets for deletion", len(claimed))

        from filomesa.usecase.media.delete_helper import delete_claimed_assets_storage_and_db

        deleted_count, error_count = await delete_claimed_assets_storage_and_db(
            self._uow,
            self._storage,
            claimed,
        )

        return CleanupExpiredTemporaryAssetsUseCaseResult(
            claimed_count=len(claimed),
            deleted_count=deleted_count,
            error_count=error_count,
        )
