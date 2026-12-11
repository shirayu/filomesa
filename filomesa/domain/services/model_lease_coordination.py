"""Application boundary for model-scoped distributed coordination."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from filomesa.domain.value_objects.model_identifier import ModelIdentifier


@runtime_checkable
class ModelLeaseCoordinationLockInterface(Protocol):
    """Async context manager held through every provider-facing critical section."""

    async def __aenter__(self) -> ModelLeaseCoordinationLockInterface: ...  # pragma: no cover

    async def __aexit__(self, exc_type: object, exc_value: object, traceback: object) -> None: ...  # pragma: no cover


@runtime_checkable
class ModelLeaseCoordinationInterface(Protocol):
    """Serialize operations by canonical model identity."""

    def lock(self, model_identifier: ModelIdentifier) -> ModelLeaseCoordinationLockInterface: ...  # pragma: no cover
