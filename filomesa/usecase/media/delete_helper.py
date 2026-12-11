"""Helper function for deleting claimed media assets from storage and DB."""

from __future__ import annotations

import logging

from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.identifiers import MediaAssetId
from filomesa.domain.value_objects.media_object_key import MediaObjectKey, MediaObjectPrefix

logger = logging.getLogger(__name__)


async def delete_claimed_assets_storage_and_db(
    uow: UnitOfWorkInterface,
    storage: MediaStorageInterface,
    claimed: list[tuple[MediaAssetId, list[MediaObjectKey]]],
) -> tuple[int, int]:
    """Delete storage objects and DB rows for claimed assets.

    Returns a tuple of (deleted_count, error_count).
    """
    # lint: primitive-type-exempt - typed MediaAssetId list returned by cleanup helper
    deleted_ids, error_count = await delete_claimed_assets_storage_and_db_with_ids(uow, storage, claimed)
    return len(deleted_ids), error_count


async def delete_claimed_assets_storage_and_db_with_ids(
    uow: UnitOfWorkInterface,
    storage: MediaStorageInterface,
    claimed: list[tuple[MediaAssetId, list[MediaObjectKey]]],
) -> tuple[list[MediaAssetId], int]:
    """Delete storage objects and DB rows for claimed assets.

    Enters and exits ``uow`` itself for the DB-delete step. Callers that already
    have ``uow`` open (for example, an immediate post-commit fast path reusing the
    same unit of work after its own commit) must use
    ``delete_claimed_assets_storage_and_db_uow_entered`` instead, to avoid
    re-entering an already-open unit of work.

    Returns a tuple of (deleted_asset_ids, error_count). The deleted IDs are the assets whose
    storage deletion succeeded and whose claimed DB rows were then deleted.
    """
    if not claimed:
        return [], 0

    # lint: primitive-type-exempt - typed MediaAssetId list returned by cleanup helper
    succeeded_asset_ids, error_count = await _delete_claimed_storage(storage, claimed)

    deleted_count = 0
    if succeeded_asset_ids:
        async with uow:
            deleted_count = await uow.media_asset_cleanup.delete_claimed(succeeded_asset_ids)
            await uow.commit()

    return succeeded_asset_ids[:deleted_count], error_count


async def delete_claimed_assets_storage_and_db_uow_entered(
    uow: UnitOfWorkInterface,
    storage: MediaStorageInterface,
    claimed: list[tuple[MediaAssetId, list[MediaObjectKey]]],
) -> tuple[list[MediaAssetId], int]:
    """Delete storage objects and DB rows for claimed assets, using an already-open ``uow``.

    The caller must have already entered ``uow`` (``async with uow:``); this
    function never enters or exits it. Returns a tuple of (deleted_asset_ids,
    error_count), same semantics as ``delete_claimed_assets_storage_and_db_with_ids``.
    """
    if not claimed:
        return [], 0

    # lint: primitive-type-exempt - typed MediaAssetId list returned by cleanup helper
    succeeded_asset_ids, error_count = await _delete_claimed_storage(storage, claimed)

    deleted_count = 0
    if succeeded_asset_ids:
        deleted_count = await uow.media_asset_cleanup.delete_claimed(succeeded_asset_ids)
        await uow.commit()

    return succeeded_asset_ids[:deleted_count], error_count


async def _delete_claimed_storage(
    storage: MediaStorageInterface,
    claimed: list[tuple[MediaAssetId, list[MediaObjectKey]]],
) -> tuple[list[MediaAssetId], int]:
    succeeded_asset_ids: list[MediaAssetId] = []
    error_count = 0

    for asset_id, storage_keys in claimed:
        asset_prefix = _derive_asset_prefix(storage_keys)
        try:
            if asset_prefix is not None:
                await storage.delete_prefix(asset_prefix)
            else:
                for key in storage_keys:
                    await storage.delete(key)
            succeeded_asset_ids.append(asset_id)
            logger.info("Deleted storage for claimed asset: %s", asset_id)
        except Exception:
            error_count += 1
            logger.exception("Failed to delete storage for claimed asset: %s", asset_id)

    return succeeded_asset_ids, error_count


def _derive_asset_prefix(storage_keys: list[MediaObjectKey]) -> MediaObjectPrefix | None:
    if not storage_keys:
        return None
    first = storage_keys[0].to_wire_value()
    idx = first.rfind("/")
    if idx == -1:
        return None
    prefix_str = first[: idx + 1]
    if not all(k.to_wire_value().startswith(prefix_str) for k in storage_keys):
        return None
    try:
        return MediaObjectPrefix.parse(prefix_str)
    except Exception:
        return None
