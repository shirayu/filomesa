"""Use-case-specific Unit of Work capability facets for model leases."""

from typing import Any, Protocol

from filomesa.domain.repositories.model_lease_repository import (
    ModelLeaseAcquireRepositoryInterface,
    ModelLeaseListRepositoryInterface,
    ModelLeaseProviderFailureCommandRepositoryInterface,
    ModelLeaseProviderFailureListRepositoryInterface,
    ModelLeaseProviderFailureRepositoryInterface,
    ModelLeaseQueryRepositoryInterface,
    ModelLeaseReleaseAllRepositoryInterface,
    ModelLeaseReleaseRepositoryInterface,
    ModelLeaseRenewRepositoryInterface,
    ModelLeaseSchedulerQueryRepositoryInterface,
)
from filomesa.domain.services.model_lease_coordination import ModelLeaseCoordinationInterface


# lint: uow-exempt - shared context facet is inherited by registered lease capability facets
class _LeaseUowContext(Protocol):
    async def commit(self) -> None: ...  # pragma: no cover

    async def __aenter__(self) -> Any: ...  # pragma: no cover

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: object,
    ) -> None: ...  # pragma: no cover


# lint: uow-exempt - capability facet is registered on UnitOfWorkInterface
class AcquireModelLeaseUnitOfWorkInterface(_LeaseUowContext, Protocol):
    @property
    def model_lease_acquire(self) -> ModelLeaseAcquireRepositoryInterface: ...  # pragma: no cover

    @property
    def model_lease_coordination(self) -> ModelLeaseCoordinationInterface: ...  # pragma: no cover


# lint: uow-exempt - capability facet is registered on UnitOfWorkInterface
class RenewModelLeaseUnitOfWorkInterface(_LeaseUowContext, Protocol):
    @property
    def model_lease_query(self) -> ModelLeaseQueryRepositoryInterface: ...  # pragma: no cover

    @property
    def model_lease_renew(self) -> ModelLeaseRenewRepositoryInterface: ...  # pragma: no cover

    @property
    def model_lease_coordination(self) -> ModelLeaseCoordinationInterface: ...  # pragma: no cover


# lint: uow-exempt - capability facet is registered on UnitOfWorkInterface
class ReleaseModelLeaseUnitOfWorkInterface(_LeaseUowContext, Protocol):
    @property
    def model_lease_release(self) -> ModelLeaseReleaseRepositoryInterface: ...  # pragma: no cover

    @property
    def model_lease_coordination(self) -> ModelLeaseCoordinationInterface: ...  # pragma: no cover


# lint: uow-exempt - capability facet is registered on UnitOfWorkInterface
class ReleaseAllModelLeasesUnitOfWorkInterface(_LeaseUowContext, Protocol):
    @property
    def model_lease_release_all(self) -> ModelLeaseReleaseAllRepositoryInterface: ...  # pragma: no cover

    @property
    def model_lease_coordination(self) -> ModelLeaseCoordinationInterface: ...  # pragma: no cover


# lint: uow-exempt - capability facet is registered on UnitOfWorkInterface
class ListModelLeaseUnitOfWorkInterface(_LeaseUowContext, Protocol):
    @property
    def model_lease_list(self) -> ModelLeaseListRepositoryInterface: ...  # pragma: no cover


# lint: uow-exempt - capability facet is registered on UnitOfWorkInterface
class SchedulerModelLeaseUnitOfWorkInterface(_LeaseUowContext, Protocol):
    """Capability facet consumed by the backend keep-alive scheduler job."""

    @property
    def model_lease_scheduler_query(self) -> ModelLeaseSchedulerQueryRepositoryInterface: ...  # pragma: no cover

    @property
    def model_lease_coordination(self) -> ModelLeaseCoordinationInterface: ...  # pragma: no cover

    @property
    def model_lease_provider_failure(
        self,
    ) -> ModelLeaseProviderFailureRepositoryInterface: ...  # pragma: no cover


# lint: uow-exempt - capability facet is registered on UnitOfWorkInterface
class UnloadModelLeaseUnitOfWorkInterface(_LeaseUowContext, Protocol):
    """Capability facet consumed by the explicit unload guard use case."""

    @property
    def model_lease_scheduler_query(self) -> ModelLeaseSchedulerQueryRepositoryInterface: ...  # pragma: no cover

    @property
    def model_lease_coordination(self) -> ModelLeaseCoordinationInterface: ...  # pragma: no cover

    @property
    def model_lease_provider_failure(
        self,
    ) -> ModelLeaseProviderFailureCommandRepositoryInterface: ...  # pragma: no cover


# lint: uow-exempt - capability facet is registered on UnitOfWorkInterface
class ProviderFailureModelLeaseUnitOfWorkInterface(_LeaseUowContext, Protocol):
    """Capability facet used to read the provider-control failure projection."""

    @property
    def model_lease_provider_failure(
        self,
    ) -> ModelLeaseProviderFailureListRepositoryInterface: ...  # pragma: no cover
