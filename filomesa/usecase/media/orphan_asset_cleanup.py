"""DB-driven cleanup of persistent media assets that lost their last message link.

Replaces the legacy S3-listing orphan scan: candidates are read from
``unreferenced_since`` recorded by the delete-transaction producer (see
``mark_unreferenced_assets``), evaluated against the sampled effective media
cleanup policy, and claimed atomically before storage/DB deletion.

Policy admission sampling contract
-----------------------------------
- The system policy is sampled once per run, before the first candidate page is read.
- Each target owner's setting is sampled once per candidate page, before that
  page's candidates are evaluated.
- ``admission_now`` is sampled from the database server clock immediately before
  each page's eligibility evaluation; the application process clock is never used
  to decide eligibility.
- A policy change committed before a sample's start is visible to that sample.
  A policy change committed after a sample's start does not retroactively cancel
  admissions already computed from that sample, even if the claim transaction has
  not yet committed. The next sample (next run or next page) picks up the change.

Inventory pass contract
------------------------
A run walks candidate pages, by ascending asset id cursor, until either its claim
batch is full or a full inventory pass completes (the cursor reaches the end and
becomes None). Pages containing only ``never``/not-yet-eligible candidates do not
stop the walk, so later eligible candidates within the same completed pass are not
skipped. No absolute wall-clock deadline is enforced across job timeouts, restarts,
or failures; operators observe scanned page/candidate counts and the job timeout.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta

from pydantic import Field

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.media_asset_cleanup_repository import OrphanCandidateRecord
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.identifiers import DurationSeconds, MediaAssetId
from filomesa.domain.value_objects.media_cleanup_policy import (
    MediaCleanupMode,
    MediaCleanupPolicy,
    SystemMediaCleanupPolicy,
    derive_effective_media_cleanup_policy,
)
from filomesa.domain.value_objects.system_config import SystemConfig
from filomesa.domain.value_objects.user_setting import UserSetting
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse
from filomesa.usecase.media.delete_helper import delete_claimed_assets_storage_and_db_with_ids
from filomesa.usecase.media.targeted_orphan_cleanup import claim_and_delete_orphan_assets

logger = logging.getLogger(__name__)


class CleanupOrphanedMediaAssetsUseCaseRequest(UseCaseRequest):
    """Request to run one scheduled DB-driven orphan asset cleanup pass.

    Production always constructs this request with explicit values sourced from
    ``EnvironmentCleanupOrphanedMediaJobSettings`` / ``CleanupOrphanedMediaJobSettings``
    (see ``filomesa/infrastructure/config``), which own the operational defaults.
    The field defaults below are a request-scoped fallback bound for direct/test
    construction only; the usecase layer cannot import infrastructure config.
    """

    candidate_page_limit: int = Field(default=100, ge=1, le=1000)  # lint: policy-default-exempt - see class docstring
    claim_batch_limit: int = Field(default=200, ge=1, le=10000)  # lint: policy-default-exempt - see class docstring
    claim_retry_seconds: DurationSeconds = Field(default=900, ge=1)  # lint: policy-default-exempt - see class docstring


class CleanupOrphanedMediaAssetsUseCaseResult(UseCaseResponse):
    """Result of one scheduled DB-driven orphan asset cleanup pass."""

    candidate_count: int
    blocked_count: int
    claimed_count: int
    retried_count: int
    deleted_count: int
    error_count: int
    pages_scanned: int
    inventory_pass_completed: bool


class CleanupOrphanedMediaAssetsUseCase:
    """Claim and delete PERSISTENT assets whose effective policy admits deletion now.

    Algorithm per run:
      1. Sample the system media cleanup policy once (run-start sample).
      2. Reclaim stale orphan-owned DELETING claims (worker-death recovery).
      3. Walk candidate pages by ascending asset id cursor. For each page:
         a. Sample admission_now from the DB clock and each candidate owner's
            setting before evaluating that page.
         b. Evaluate each candidate's effective policy; collect ids admitted now.
         c. Claim admitted ids in one DB transaction (re-validates eligibility).
         d. Delete storage/DB rows for claimed assets via the shared claim/delete
            primitive used by the immediate fast path.
      4. Stop when the claim batch is full or the inventory pass completes.
    """

    def __init__(self, uow: UnitOfWorkInterface, storage: MediaStorageInterface) -> None:
        self._uow = uow
        self._storage = storage

    async def execute(
        self, request: CleanupOrphanedMediaAssetsUseCaseRequest
    ) -> CleanupOrphanedMediaAssetsUseCaseResult:
        system_policy = await self._sample_system_policy()

        retried_count = await self._reclaim_stale_claims(request.claim_retry_seconds, request.claim_batch_limit)

        candidate_count = 0
        blocked_count = 0
        claimed_count = 0
        deleted_count = 0
        error_count = 0
        pages_scanned = 0
        inventory_pass_completed = False

        cursor: MediaAssetId | None = None
        while claimed_count < request.claim_batch_limit:
            async with self._uow:
                page = await self._uow.media_asset_cleanup.page_orphan_candidates(
                    cursor=cursor,
                    limit=request.candidate_page_limit,
                )
                await self._uow.commit()
            pages_scanned += 1
            candidate_count += len(page.items)

            if page.items:
                # lint: primitive-type-exempt - typed MediaAssetId list returned by policy evaluation
                admitted_ids, page_blocked = await self._evaluate_page(system_policy, page.items)
                blocked_count += page_blocked

                remaining_capacity = request.claim_batch_limit - claimed_count
                to_claim = admitted_ids[:remaining_capacity]
                if to_claim:
                    d, e = await self._claim_and_delete(to_claim)
                    claimed_count += len(to_claim)
                    deleted_count += d
                    error_count += e

            cursor = page.next_cursor
            if cursor is None:
                inventory_pass_completed = True
                break

        return CleanupOrphanedMediaAssetsUseCaseResult(
            candidate_count=candidate_count,
            blocked_count=blocked_count,
            claimed_count=claimed_count,
            retried_count=retried_count,
            deleted_count=deleted_count,
            error_count=error_count,
            pages_scanned=pages_scanned,
            inventory_pass_completed=inventory_pass_completed,
        )

    async def _sample_system_policy(self) -> SystemMediaCleanupPolicy:
        async with self._uow:
            config = await self._uow.system_config.get()
            await self._uow.commit()
        return config.media_cleanup_policy if config is not None else SystemConfig().media_cleanup_policy

    async def _reclaim_stale_claims(self, claim_retry_seconds: DurationSeconds, claim_batch_limit: int) -> int:
        async with self._uow:
            db_now = await self._uow.media_asset_cleanup.get_db_now()
            stale_before = db_now - timedelta(seconds=claim_retry_seconds)
            claimed = await self._uow.media_asset_cleanup.reclaim_stale_orphan_claims(
                stale_before=stale_before,
                batch_size=claim_batch_limit,
            )
            await self._uow.commit()
        if not claimed:
            return 0
        logger.info("Reclaimed %d stale orphan cleanup claims for retry", len(claimed))
        # lint: primitive-type-exempt - typed MediaAssetId list returned by cleanup helper
        deleted_ids, _error_count = await delete_claimed_assets_storage_and_db_with_ids(
            self._uow, self._storage, claimed
        )
        return len(deleted_ids)

    async def _evaluate_page(
        self,
        system_policy: SystemMediaCleanupPolicy,
        items: tuple[OrphanCandidateRecord, ...],
    ) -> tuple[list[MediaAssetId], int]:
        # lint: primitive-type-exempt - typed UserId list deduplicated from candidate records
        target_owner_ids = list(dict.fromkeys(item.owner_user_id for item in items))

        async with self._uow:
            stored_settings = await self._uow.user_setting_query.get_by_user_ids(target_owner_ids)
            admission_now = await self._uow.media_asset_cleanup.get_db_now()
            await self._uow.commit()

        admitted: list[MediaAssetId] = []
        blocked = 0
        for item in items:
            setting_result = stored_settings.get(item.owner_user_id)
            user_policy = (
                setting_result.setting.media_cleanup.media_cleanup_policy
                if setting_result is not None
                else UserSetting(user_id=item.owner_user_id).media_cleanup.media_cleanup_policy
            )
            try:
                effective = derive_effective_media_cleanup_policy(system_policy, user_policy)
            except AppException:
                logger.warning("Ignoring invalid user media cleanup policy for user %s", item.owner_user_id)
                blocked += 1
                continue
            if _is_admitted_now(
                effective_policy=effective,
                unreferenced_since=item.unreferenced_since,
                admission_now=admission_now,
            ):
                admitted.append(item.media_asset_id)
            else:
                blocked += 1
        return admitted, blocked

    async def _claim_and_delete(self, media_asset_ids: list[MediaAssetId]) -> tuple[int, int]:
        async with self._uow:
            deleted_count, error_count = await claim_and_delete_orphan_assets(self._uow, self._storage, media_asset_ids)
        return deleted_count, error_count


def _is_admitted_now(
    *,
    effective_policy: MediaCleanupPolicy,
    unreferenced_since: datetime,
    admission_now: datetime,
) -> bool:
    """Evaluate whether a candidate is eligible for deletion under a sampled admission."""
    if effective_policy.mode is MediaCleanupMode.NEVER:
        return False
    if effective_policy.mode is MediaCleanupMode.IMMEDIATE:
        return True
    delayed_seconds = effective_policy.delayed_seconds or 0
    return unreferenced_since + timedelta(seconds=delayed_seconds) <= admission_now
