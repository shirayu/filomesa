"""Admin media management use cases."""

from __future__ import annotations

from filomesa.domain.repositories.admin_media_scan_run_repository import AdminMediaScanRunListFilters
from filomesa.domain.repositories.media_asset_cleanup_repository import AdminMediaAssetListFilters
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.identifiers import DurationSeconds, ScanRunId
from filomesa.usecase.media.admin_media_cleanup_filter import (
    get_db_now,
    list_assets_filtered_by_cleanup_status,
    list_assets_page,
    sample_system_policy,
)
from filomesa.usecase.media.admin_media_models import (
    MAX_ADMIN_MEDIA_LIST_LIMIT,
    MAX_ADMIN_MEDIA_OPERATION_ITEMS,
    AdminMediaAssetListRequest,
    AdminMediaAssetListResponse,
    AdminMediaAssetOperationRequest,
    AdminMediaCreateScanRunRequest,
    AdminMediaDeleteOrphansRequest,
    AdminMediaOperationKind,
    AdminMediaOperationResponse,
    AdminMediaOrphanListRequest,
    AdminMediaOrphanListResponse,
    AdminMediaOrphanSort,
    AdminMediaScanRunListResponse,
    AdminMediaScanRunResponse,
)
from filomesa.usecase.media.admin_media_orphan_scan import (
    delete_orphan_candidates,
    orphan_dry_run_items,
    scan_orphan_candidates,
)
from filomesa.usecase.media.admin_media_result_helpers import (
    build_asset_operation_response,
    dry_run_asset_item,
    operation_response,
    validate_operation_reason,
)
from filomesa.usecase.media.admin_media_scan_runs import (
    create_scan_run,
    get_scan_run,
    list_scan_runs,
)
from filomesa.usecase.media.delete_helper import delete_claimed_assets_storage_and_db_with_ids
from filomesa.usecase.media.pagination_cursor import decode_offset_cursor


class AdminMediaUseCase:
    """Admin media management application service."""

    def __init__(
        self,
        uow: UnitOfWorkInterface,
        storage: MediaStorageInterface,
        *,
        claim_retry_seconds: DurationSeconds,
    ) -> None:
        self._uow = uow
        self._storage = storage
        self._claim_retry_seconds = claim_retry_seconds

    async def list_assets(self, request: AdminMediaAssetListRequest) -> AdminMediaAssetListResponse:
        base_filters = AdminMediaAssetListFilters(
            **request.model_dump(exclude={"cursor", "cleanup_status"}),
            offset=decode_offset_cursor(request.cursor),
        )
        system_policy = await sample_system_policy(self._uow)
        now = await get_db_now(self._uow)

        if request.cleanup_status is None:
            return await list_assets_page(
                self._uow,
                base_filters,
                system_policy=system_policy,
                claim_retry_seconds=self._claim_retry_seconds,
                now=now,
            )

        return await list_assets_filtered_by_cleanup_status(
            self._uow,
            base_filters,
            request.cleanup_status,
            system_policy=system_policy,
            claim_retry_seconds=self._claim_retry_seconds,
            now=now,
        )

    async def delete_assets(self, request: AdminMediaAssetOperationRequest) -> AdminMediaOperationResponse:
        validate_operation_reason(request.dry_run, request.reason)
        if request.dry_run:
            return await self._dry_run_assets(request, AdminMediaOperationKind.DELETE_ASSETS)
        async with self._uow:
            claimed = await self._uow.media_asset_cleanup.claim_admin_assets_for_delete(
                list(request.media_asset_ids),
                batch_limit=request.batch_limit,
            )
            await self._uow.commit()
        deleted_media_asset_ids, storage_error_count = await delete_claimed_assets_storage_and_db_with_ids(
            self._uow,
            self._storage,
            [(item.media_asset_id, list(item.storage_keys)) for item in claimed],
        )
        return build_asset_operation_response(
            kind=AdminMediaOperationKind.DELETE_ASSETS,
            dry_run=False,
            selected_ids=request.media_asset_ids,
            claimed=claimed,
            deleted_media_asset_ids=set(deleted_media_asset_ids),
            storage_error_count=storage_error_count,
        )

    async def retry_deleting(self, request: AdminMediaAssetOperationRequest) -> AdminMediaOperationResponse:
        validate_operation_reason(request.dry_run, request.reason)
        if request.dry_run:
            return await self._dry_run_assets(request, AdminMediaOperationKind.RETRY_DELETING)
        async with self._uow:
            claimed = await self._uow.media_asset_cleanup.claim_admin_deleting_assets(
                list(request.media_asset_ids),
                batch_limit=request.batch_limit,
            )
        deleted_media_asset_ids, storage_error_count = await delete_claimed_assets_storage_and_db_with_ids(
            self._uow,
            self._storage,
            [(item.media_asset_id, list(item.storage_keys)) for item in claimed],
        )
        return build_asset_operation_response(
            kind=AdminMediaOperationKind.RETRY_DELETING,
            dry_run=False,
            selected_ids=request.media_asset_ids,
            claimed=claimed,
            deleted_media_asset_ids=set(deleted_media_asset_ids),
            storage_error_count=storage_error_count,
        )

    async def list_orphans(self, request: AdminMediaOrphanListRequest) -> AdminMediaOrphanListResponse:
        candidates, next_cursor, scanned_count, truncated = await scan_orphan_candidates(
            self._uow,
            self._storage,
            older_than_seconds=request.older_than_seconds,
            limit=request.limit,
            cursor=request.cursor,
            sort=request.sort,
            scan_max_pages=request.scan_max_pages,
            target_candidate_tokens=None,
            page_limit=MAX_ADMIN_MEDIA_LIST_LIMIT,
        )
        return AdminMediaOrphanListResponse(
            items=tuple(candidates),
            next_cursor=next_cursor,
            scanned_count=scanned_count,
            truncated=truncated,
        )

    async def delete_orphans(self, request: AdminMediaDeleteOrphansRequest) -> AdminMediaOperationResponse:
        validate_operation_reason(request.dry_run, request.reason)
        target_candidate_tokens = set(request.orphan_candidate_ids[: request.batch_limit])
        candidates, _next_cursor, _scanned_count, _truncated = await scan_orphan_candidates(
            self._uow,
            self._storage,
            older_than_seconds=request.older_than_seconds,
            limit=request.batch_limit,
            cursor=request.cursor,
            sort=AdminMediaOrphanSort.LAST_MODIFIED_DESC,
            scan_max_pages=request.scan_max_pages,
            target_candidate_tokens=target_candidate_tokens,
            page_limit=MAX_ADMIN_MEDIA_LIST_LIMIT,
        )
        if request.dry_run:
            items = orphan_dry_run_items(request.orphan_candidate_ids[: request.batch_limit], candidates)
            return operation_response(
                kind=AdminMediaOperationKind.DELETE_ORPHANED_STORAGE,
                dry_run=True,
                items=items,
            )
        return await delete_orphan_candidates(
            self._storage, request.orphan_candidate_ids[: request.batch_limit], candidates
        )

    async def create_scan_run(self, request: AdminMediaCreateScanRunRequest) -> AdminMediaScanRunResponse:
        return await create_scan_run(self._uow, self._storage, request)

    async def list_scan_runs(
        self,
        filters: AdminMediaScanRunListFilters | None = None,
    ) -> AdminMediaScanRunListResponse:
        return await list_scan_runs(self._uow, filters)

    async def get_scan_run(self, scan_run_id: ScanRunId) -> AdminMediaScanRunResponse:
        return await get_scan_run(self._uow, scan_run_id)

    async def _dry_run_assets(
        self, request: AdminMediaAssetOperationRequest, kind: AdminMediaOperationKind
    ) -> AdminMediaOperationResponse:
        async with self._uow:
            page = await self._uow.media_asset_cleanup.list_admin_assets(
                AdminMediaAssetListFilters(
                    media_asset_ids=request.media_asset_ids,
                    limit=min(request.batch_limit, MAX_ADMIN_MEDIA_OPERATION_ITEMS),
                )
            )
        records = {item.media_asset_id: item for item in page.items if item.media_asset_id in request.media_asset_ids}
        items = tuple(dry_run_asset_item(asset_id, records.get(asset_id), kind) for asset_id in request.media_asset_ids)
        return operation_response(kind=kind, dry_run=True, items=items)
