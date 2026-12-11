"""Use cases for user media inventory, deletion, and cleanup."""

from __future__ import annotations

from datetime import UTC, datetime

from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.usecase.media.inventory_models import (
    CleanupUserMediaUseCaseRequest,
    CleanupUserMediaUseCaseResponse,
    ListUserMediaUseCaseRequest,
    ListUserMediaUseCaseResponse,
    MediaListSummary,
    MediaVariantResponseItem,
    UserMediaItem,
    UserMediaItemStatus,
)
from filomesa.usecase.media.pagination_cursor import decode_offset_cursor

__all__ = [
    "CleanupUserMediaUseCase",
    "CleanupUserMediaUseCaseRequest",
    "CleanupUserMediaUseCaseResponse",
    "ListUserMediaUseCase",
    "ListUserMediaUseCaseRequest",
    "ListUserMediaUseCaseResponse",
    "UserMediaItem",
]


class ListUserMediaUseCase:
    """List logical media assets owned by a user."""

    def __init__(self, uow: UnitOfWorkInterface) -> None:
        self._uow = uow

    async def execute(self, request: ListUserMediaUseCaseRequest) -> ListUserMediaUseCaseResponse:
        offset = decode_offset_cursor(request.cursor)
        async with self._uow:
            rows = await self._uow.media_asset_list.list_by_owner(
                request.user_id,
                status=request.status,
                purpose=request.purpose,
                sort=request.sort,
                limit=request.limit + 1,
                offset=offset,
            )
            summary_dict = await self._uow.media_asset_list.get_summary_by_owner(
                request.user_id,
                status=request.status,
                purpose=request.purpose,
            )
        page_rows = rows[: request.limit]
        items: list[UserMediaItem] = []
        for asset, referenced_session_count, referenced in page_rows:
            original = next(variant for variant in asset.variants if variant.kind.value == "original")

            if asset.state.value == "temporary":
                status = UserMediaItemStatus.TEMPORARY
            elif referenced:
                status = UserMediaItemStatus.IN_USE
            else:
                status = UserMediaItemStatus.UNREFERENCED

            variants = tuple(
                MediaVariantResponseItem(
                    kind=v.kind.value,
                    content_type=v.content_type,
                    size_bytes=v.size_bytes,
                    image_properties=v.image_properties,
                    audio_properties=v.audio_properties,
                )
                for v in asset.variants
            )

            items.append(
                UserMediaItem(
                    media_asset_id=asset.id,
                    status=status,
                    state=asset.state,
                    purpose=asset.purpose,
                    display_name=asset.original_filename or str(asset.id),
                    original_filename=asset.original_filename,
                    source_size_bytes=asset.source_size_bytes,
                    original_variant_size_bytes=original.size_bytes,
                    stored_size_bytes=sum(variant.size_bytes for variant in asset.variants),
                    created_at=asset.created_at,
                    content_type=original.content_type,
                    expires_at=asset.expires_at,
                    referenced_session_count=referenced_session_count if referenced else 0,
                    image_properties=original.image_properties,
                    audio_properties=original.audio_properties,
                    variants=variants,
                )
            )
        next_cursor = str(offset + request.limit) if len(rows) > request.limit else None

        summary = MediaListSummary(
            total_source_size_bytes=summary_dict["total_source_size_bytes"],
            total_original_variant_size_bytes=summary_dict["total_original_variant_size_bytes"],
            total_stored_size_bytes=summary_dict["total_stored_size_bytes"],
            total_variants_count=summary_dict["total_variants_count"],
            temporary_count=summary_dict["temporary_count"],
            in_use_count=summary_dict["in_use_count"],
            unreferenced_count=summary_dict["unreferenced_count"],
            vision_count=summary_dict["vision_count"],
            audio_count=summary_dict["audio_count"],
            document_count=summary_dict["document_count"],
        )

        return ListUserMediaUseCaseResponse(items=tuple(items), next_cursor=next_cursor, summary=summary)


class CleanupUserMediaUseCase:
    """Clean unused media from one user's storage prefix using DB manifest as SoT."""

    def __init__(self, storage: MediaStorageInterface, uow: UnitOfWorkInterface) -> None:
        self._storage = storage
        self._uow = uow

    async def execute(self, request: CleanupUserMediaUseCaseRequest) -> CleanupUserMediaUseCaseResponse:
        cutoff = datetime.now(UTC)

        # Claim temporary and/or unreferenced assets owned by the user
        async with self._uow:
            claimed = await self._uow.media_asset_cleanup.claim_user_cleanup_batch(
                owner_user_id=request.user_id,
                delete_orphaned=request.delete_orphaned_storage,
                delete_expired_temporary=request.delete_expired_pending,
                cutoff=cutoff,
                limit=request.limit,
            )
            await self._uow.commit()

        if not claimed:
            return CleanupUserMediaUseCaseResponse(
                deleted_count=0,
                skipped_count=0,
                deleted_keys=(),
                next_cursor=None,
            )

        from filomesa.usecase.media.delete_helper import delete_claimed_assets_storage_and_db

        deleted_count, error_count = await delete_claimed_assets_storage_and_db(
            self._uow,
            self._storage,
            claimed,
        )

        # Map storage keys of deleted assets to return for compatibility
        deleted_keys: list[MediaObjectKey] = []
        for _, keys in claimed:
            deleted_keys.extend(keys)

        # If we claimed a full page, indicate there might be more
        next_cursor = "next" if len(claimed) >= request.limit else None

        return CleanupUserMediaUseCaseResponse(
            deleted_count=deleted_count,
            skipped_count=error_count,
            deleted_keys=tuple(deleted_keys),
            next_cursor=next_cursor,
        )
