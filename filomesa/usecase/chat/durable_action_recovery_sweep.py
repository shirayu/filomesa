"""Mandatory startup recovery sweep for stale durable actions."""

from __future__ import annotations

from collections.abc import Callable

from pydantic import BaseModel, ConfigDict

from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.identifiers import ActionId
from filomesa.usecase.chat.durable_action_settlement import expire_action_with_fallback

UnitOfWorkFactory = Callable[[], UnitOfWorkInterface]


class RecoverySweepResult(BaseModel):
    """Outcome of one mandatory recovery sweep pass."""

    model_config = ConfigDict(frozen=True)

    recovered_action_ids: tuple[ActionId, ...]


async def run_mandatory_recovery_sweep(uow_factory: UnitOfWorkFactory) -> RecoverySweepResult:
    """Expire every durable action whose claim or lease window has already lapsed.

    Runs once per supervisor generation, before startup can succeed. Any
    fallback mismatch or settlement rejection raises and the caller must treat
    the sweep as failed; this function never silently drops a stale action.
    """
    listing_uow = uow_factory()
    async with listing_uow:
        now = await listing_uow.durable_action.get_db_now()
        stale_actions = await listing_uow.durable_action_recovery.list_recoverable_actions(now=now)

    recovered_action_ids: list[ActionId] = []
    for action in stale_actions:
        await expire_action_with_fallback(
            uow=uow_factory(),
            action=action,
            result={},
        )
        recovered_action_ids.append(action.action_id)
    return RecoverySweepResult(recovered_action_ids=tuple(recovered_action_ids))
