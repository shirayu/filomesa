"""Repository contract for listing durable actions the mandatory sweep must recover."""

from collections.abc import Sequence
from datetime import datetime
from typing import Protocol, runtime_checkable

from filomesa.domain.value_objects.durable_action_state import DurableActionRecord


@runtime_checkable
class DurableActionRecoveryQueryRepositoryInterface(Protocol):
    async def list_recoverable_actions(
        self,
        *,
        now: datetime,
    ) -> Sequence[DurableActionRecord]: ...  # pragma: no cover
