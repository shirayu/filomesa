"""Best-effort immediate cleanup of media made orphaned by a committed message delete."""

from __future__ import annotations

import logging
from collections.abc import Iterable

from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.identifiers import UserId
from filomesa.domain.value_objects.media_cleanup_policy import (
    MediaCleanupMode,
    SystemMediaCleanupPolicy,
    derive_effective_media_cleanup_policy,
)
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.domain.value_objects.system_config import SystemConfig
from filomesa.domain.value_objects.user_setting import UserSetting
from filomesa.usecase.media.targeted_orphan_cleanup import (
    TargetedOrphanCleanupUseCase,
    TargetedOrphanCleanupUseCaseRequest,
)

logger = logging.getLogger(__name__)


async def cleanup_deleted_message_media(
    *,
    uow: UnitOfWorkInterface,
    storage: MediaStorageInterface | None,
    user_id: UserId,
    media_keys: Iterable[MediaObjectKey],
) -> None:
    """Claim and delete now-unreferenced assets when the effective policy is immediate.

    This function is called only after the owning database transaction commits.
    It resolves affected storage keys to media asset ids and calls the same
    targeted claim/delete primitive used by the scheduled cleanup job, so a
    re-reference race is closed identically on both paths. Every failure is
    logged and swallowed: the scheduled job's stale-claim retry recovers from
    storage failures or a missed hook.
    """
    if storage is None:
        return
    keys = tuple(dict.fromkeys(media_keys))
    if not keys:
        return

    try:
        config = await uow.system_config.get()
        system_policy: SystemMediaCleanupPolicy = (
            config.media_cleanup_policy if config is not None else SystemConfig().media_cleanup_policy
        )
        setting_result = await uow.user_setting_query.get_by_user_id(user_id)
        user_policy = (
            setting_result.setting.media_cleanup.media_cleanup_policy
            if setting_result is not None
            else UserSetting(user_id=user_id).media_cleanup.media_cleanup_policy
        )
        effective = derive_effective_media_cleanup_policy(system_policy, user_policy)
        if effective.mode is not MediaCleanupMode.IMMEDIATE:
            return
        media_asset_ids = await uow.media_asset_cleanup.resolve_asset_ids_by_storage_keys(keys)
    except Exception:
        logger.exception("Failed to resolve immediate media cleanup after message deletion")
        return

    if not media_asset_ids:
        return

    try:
        result = await TargetedOrphanCleanupUseCase(uow, storage).execute(
            TargetedOrphanCleanupUseCaseRequest(media_asset_ids=tuple(media_asset_ids))
        )
        logger.info(
            "Immediate orphan cleanup after message deletion: claimed=%d deleted=%d errors=%d",
            result.claimed_count,
            result.deleted_count,
            result.error_count,
        )
    except Exception:
        logger.exception("Failed to delete media made orphaned by message deletion")
