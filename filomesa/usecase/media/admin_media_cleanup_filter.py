"""List-assets cleanup status projection and scan-to-fill filter for admin media.

Split out of `admin_media.py` to keep that file under the backend line-count
policy; this module owns the policy-sampling and cleanup_status filtering
logic used exclusively by `AdminMediaUseCase.list_assets`.
"""

from __future__ import annotations

from datetime import datetime

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.media_asset_cleanup_repository import (
    AdminMediaAssetListFilters,
    AdminMediaAssetRecord,
    AdminMediaCleanupStatus,
)
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.identifiers import DurationSeconds, UserId
from filomesa.domain.value_objects.media_cleanup_policy import (
    MediaCleanupPolicy,
    SystemMediaCleanupPolicy,
    derive_effective_media_cleanup_policy,
)
from filomesa.domain.value_objects.system_config import SystemConfig
from filomesa.domain.value_objects.user_setting import UserSetting
from filomesa.usecase.media.admin_media_models import AdminMediaAssetItem, AdminMediaAssetListResponse
from filomesa.usecase.media.admin_media_result_helpers import asset_items_from_records
from filomesa.usecase.media.pagination_cursor import decode_offset_cursor, encode_offset_cursor


async def sample_system_policy(uow: UnitOfWorkInterface) -> SystemMediaCleanupPolicy:
    async with uow:
        config = await uow.system_config.get()
    return config.media_cleanup_policy if config is not None else SystemConfig().media_cleanup_policy


async def get_db_now(uow: UnitOfWorkInterface) -> datetime:
    async with uow:
        return await uow.media_asset_cleanup.get_db_now()


async def resolve_effective_policies(
    uow: UnitOfWorkInterface,
    system_policy: SystemMediaCleanupPolicy,
    records: tuple[AdminMediaAssetRecord, ...],
) -> dict[UserId, MediaCleanupPolicy]:
    # lint: primitive-type-exempt - typed UserId list deduplicated from admin asset records
    owner_ids = list(dict.fromkeys(record.owner_user_id for record in records))
    if not owner_ids:
        return {}
    async with uow:
        stored_settings = await uow.user_setting_query.get_by_user_ids(owner_ids)
    resolved: dict[UserId, MediaCleanupPolicy] = {}
    for owner_id in owner_ids:
        setting_result = stored_settings.get(owner_id)
        user_policy = (
            setting_result.setting.media_cleanup.media_cleanup_policy
            if setting_result is not None
            else UserSetting(user_id=owner_id).media_cleanup.media_cleanup_policy
        )
        try:
            resolved[owner_id] = derive_effective_media_cleanup_policy(system_policy, user_policy)
        except AppException:
            # Left unresolved: asset_items_from_records treats a missing owner
            # entry as BLOCKED, mirroring the scheduler's catch-and-skip.
            continue
    return resolved


async def list_assets_page(
    uow: UnitOfWorkInterface,
    filters: AdminMediaAssetListFilters,
    *,
    system_policy: SystemMediaCleanupPolicy,
    claim_retry_seconds: DurationSeconds,
    now: datetime,
) -> AdminMediaAssetListResponse:
    """List one unfiltered admin asset page with the cleanup status projection applied."""
    async with uow:
        page = await uow.media_asset_cleanup.list_admin_assets(filters)
    effective_policy_by_owner = await resolve_effective_policies(uow, system_policy, page.items)
    items = asset_items_from_records(
        page.items,
        system_policy=system_policy,
        effective_policy_by_owner=effective_policy_by_owner,
        claim_retry_seconds=claim_retry_seconds,
        now=now,
    )
    return AdminMediaAssetListResponse(items=tuple(items), next_cursor=page.next_cursor)


async def list_assets_filtered_by_cleanup_status(
    uow: UnitOfWorkInterface,
    base_filters: AdminMediaAssetListFilters,
    cleanup_status: AdminMediaCleanupStatus,
    *,
    system_policy: SystemMediaCleanupPolicy,
    claim_retry_seconds: DurationSeconds,
    now: datetime,
) -> AdminMediaAssetListResponse:
    """Scan underlying DB pages to fill an admin list request to a computed status filter.

    cleanup_status is a backend-computed field, not a DB column, so the
    repository cannot filter on it. This loop pulls underlying
    `list_admin_assets` pages (offset-paginated, same page size as the
    requested limit) and keeps only matching rows until the requested
    limit is filled or the underlying inventory is exhausted. No
    partially-scanned underlying page is ever surfaced as an empty
    intermediate page to the caller, and no matched row is ever dropped:
    if the page that fills the quota contains surplus matches beyond the
    limit, the loop stops at the underlying row right after the last
    row actually returned (not after the whole page), so the surplus
    matched rows are re-scanned and returned on the caller's next
    request instead of being discarded.
    """
    matched: list[AdminMediaAssetItem] = []
    offset = base_filters.offset
    underlying_next_cursor: str | None = None
    while True:
        page_filters = base_filters.model_copy(update={"offset": offset})
        async with uow:
            page = await uow.media_asset_cleanup.list_admin_assets(page_filters)
        effective_policy_by_owner = await resolve_effective_policies(uow, system_policy, page.items)
        page_items = asset_items_from_records(
            page.items,
            system_policy=system_policy,
            effective_policy_by_owner=effective_policy_by_owner,
            claim_retry_seconds=claim_retry_seconds,
            now=now,
        )

        page_exhausted_underlying_row_count = 0
        stopped_mid_page = False
        for row_index, item in enumerate(page_items):
            page_exhausted_underlying_row_count = row_index + 1
            if item.cleanup_status == cleanup_status:
                matched.append(item)
                if len(matched) >= base_filters.limit:
                    stopped_mid_page = True
                    break

        if stopped_mid_page:
            underlying_next_cursor = encode_offset_cursor(offset + page_exhausted_underlying_row_count)
            break

        underlying_next_cursor = page.next_cursor
        if underlying_next_cursor is None:
            break
        offset = decode_offset_cursor(underlying_next_cursor)

    return AdminMediaAssetListResponse(items=tuple(matched), next_cursor=underlying_next_cursor)
