"""Persistence boundary for backend-owned model leases."""

from datetime import datetime
from typing import Protocol, runtime_checkable

from filomesa.domain.value_objects.identifiers import UserId
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.model_lease import (
    ModelLease,
    ModelLeaseCommandId,
    ModelLeaseCommandResult,
    ModelLeaseControl,
    ModelLeaseControlRevision,
    ModelLeaseId,
    ModelLeaseListProjection,
    ModelLeaseOwnerId,
    ModelLeaseProviderFailure,
    ModelLeaseProviderFailureState,
)


@runtime_checkable
class ModelLeaseQueryRepositoryInterface(Protocol):
    """Read-only lease queries within the caller-owned transaction."""

    async def get_db_now(self) -> datetime: ...  # pragma: no cover

    async def get_by_lease_id(self, lease_id: ModelLeaseId) -> ModelLease | None: ...  # pragma: no cover

    async def get_acquire_command(
        self,
        *,
        user_id: UserId,
        owner_id: ModelLeaseOwnerId,
        model_identifier: ModelIdentifier,
        command_id: ModelLeaseCommandId,
    ) -> ModelLeaseCommandResult | None: ...  # pragma: no cover


@runtime_checkable
class ModelLeaseAcquireRepositoryInterface(Protocol):
    """Acquire command boundary."""

    async def acquire(
        self,
        *,
        user_id: UserId,
        owner_id: ModelLeaseOwnerId,
        model_identifier: ModelIdentifier,
        command_id: ModelLeaseCommandId,
        expected_control_revision: ModelLeaseControlRevision | None = None,
    ) -> ModelLease: ...  # pragma: no cover


@runtime_checkable
class ModelLeaseRenewRepositoryInterface(Protocol):
    """Renew command boundary."""

    async def renew(
        self,
        *,
        lease_id: ModelLeaseId,
        user_id: UserId,
        owner_id: ModelLeaseOwnerId,
        model_identifier: ModelIdentifier,
    ) -> ModelLease | None: ...  # pragma: no cover


@runtime_checkable
class ModelLeaseReleaseRepositoryInterface(Protocol):
    """Release command boundary."""

    async def release(
        self,
        *,
        lease_id: ModelLeaseId,
        user_id: UserId,
        owner_id: ModelLeaseOwnerId,
        model_identifier: ModelIdentifier,
    ) -> bool: ...  # pragma: no cover


@runtime_checkable
class ModelLeaseReleaseAllRepositoryInterface(Protocol):
    """Conditional command boundary for releasing every owner of one model."""

    async def release_all(
        self,
        *,
        user_id: UserId,
        model_identifier: ModelIdentifier,
        expected_control_revision: ModelLeaseControlRevision,
    ) -> tuple[int, ModelLeaseControl]: ...  # pragma: no cover


@runtime_checkable
class ModelLeaseListRepositoryInterface(Protocol):
    """Active lease listing boundary."""

    async def list_active(self, *, user_id: UserId) -> list[ModelLease]: ...  # pragma: no cover

    async def list_projection(
        self,
        *,
        user_id: UserId,
        model_identifier: ModelIdentifier | None = None,
    ) -> ModelLeaseListProjection: ...  # pragma: no cover


@runtime_checkable
class ModelLeaseSchedulerQueryRepositoryInterface(Protocol):
    """Cross-user active lease aggregation boundary used by the keep-alive scheduler."""

    async def list_active_model_identifiers(self) -> list[ModelIdentifier]: ...  # pragma: no cover

    async def has_active_lease(self, model_identifier: ModelIdentifier) -> bool: ...  # pragma: no cover


# lint: uow-exempt - narrow facet of ModelLeaseProviderFailureRepositoryInterface, which is the UoW-registered interface
@runtime_checkable
class ModelLeaseProviderFailureCommandRepositoryInterface(Protocol):
    """Command boundary for the provider-control failure projection.

    Set/clear are scoped to one model so an unrelated model's provider result
    never invalidates another model's failure or lease state.
    """

    async def set_failure(
        self,
        *,
        model_identifier: ModelIdentifier,
        state: ModelLeaseProviderFailureState,
    ) -> ModelLeaseProviderFailure: ...  # pragma: no cover

    async def clear_failure(self, model_identifier: ModelIdentifier) -> None: ...  # pragma: no cover


# lint: uow-exempt - narrow facet of ModelLeaseProviderFailureRepositoryInterface, which is the UoW-registered interface
@runtime_checkable
class ModelLeaseProviderFailureListRepositoryInterface(Protocol):
    """Read-only boundary for projecting the provider-control failure state."""

    async def list_failures(self) -> list[ModelLeaseProviderFailure]: ...  # pragma: no cover


@runtime_checkable
class ModelLeaseProviderFailureRepositoryInterface(
    ModelLeaseProviderFailureCommandRepositoryInterface,
    ModelLeaseProviderFailureListRepositoryInterface,
    Protocol,
):
    """Composite provider-control failure persistence interface for infrastructure wiring."""

    async def clear_keep_alive_failure(self, model_identifier: ModelIdentifier) -> None:
        """Delete the model's failure row only while its state is ``KEEP_ALIVE_FAILED``.

        Zero matching rows is success, so a failure state committed by another
        path (for example an unload failure) is never removed.
        """
        ...  # pragma: no cover


@runtime_checkable
class ModelLeaseCleanupRepositoryInterface(Protocol):
    """Retention cleanup boundary for expired leases."""

    async def delete_expired(self, *, expired_before: datetime, limit: int) -> int:
        """Delete up to ``limit`` leases that expired before the cutoff, returning the count."""
        ...  # pragma: no cover


@runtime_checkable
class ModelLeaseRepositoryInterface(
    ModelLeaseQueryRepositoryInterface,
    ModelLeaseAcquireRepositoryInterface,
    ModelLeaseRenewRepositoryInterface,
    ModelLeaseReleaseRepositoryInterface,
    ModelLeaseReleaseAllRepositoryInterface,
    ModelLeaseListRepositoryInterface,
    ModelLeaseSchedulerQueryRepositoryInterface,
    ModelLeaseProviderFailureRepositoryInterface,
    ModelLeaseCleanupRepositoryInterface,
    Protocol,
):
    """Composite persistence interface retained for infrastructure wiring."""
