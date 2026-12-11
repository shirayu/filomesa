"""Dependency providers for model lease use cases."""

from fastapi import Depends

from filomesa.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
from filomesa.presentation.dependencies.infrastructure_dependencies import get_unit_of_work
from filomesa.usecase.model_lease import (
    AcquireModelLeaseUseCase,
    ListModelLeaseProviderFailuresUseCase,
    ListModelLeasesUseCase,
    ReleaseAllModelLeasesUseCase,
    ReleaseModelLeaseUseCase,
    RenewModelLeaseUseCase,
)


async def get_acquire_model_lease_usecase(
    uow: SqlAlchemyUnitOfWork = Depends(get_unit_of_work),
) -> AcquireModelLeaseUseCase:
    """Dependency provider for AcquireModelLeaseUseCase."""
    return AcquireModelLeaseUseCase(uow)


async def get_renew_model_lease_usecase(
    uow: SqlAlchemyUnitOfWork = Depends(get_unit_of_work),
) -> RenewModelLeaseUseCase:
    """Dependency provider for RenewModelLeaseUseCase."""
    return RenewModelLeaseUseCase(uow)


async def get_release_model_lease_usecase(
    uow: SqlAlchemyUnitOfWork = Depends(get_unit_of_work),
) -> ReleaseModelLeaseUseCase:
    """Dependency provider for ReleaseModelLeaseUseCase."""
    return ReleaseModelLeaseUseCase(uow)


async def get_release_all_model_leases_usecase(
    uow: SqlAlchemyUnitOfWork = Depends(get_unit_of_work),
) -> ReleaseAllModelLeasesUseCase:
    """Dependency provider for ReleaseAllModelLeasesUseCase."""
    return ReleaseAllModelLeasesUseCase(uow)


async def get_list_model_leases_usecase(
    uow: SqlAlchemyUnitOfWork = Depends(get_unit_of_work),
) -> ListModelLeasesUseCase:
    """Dependency provider for ListModelLeasesUseCase."""
    return ListModelLeasesUseCase(uow)


async def get_list_model_lease_provider_failures_usecase(
    uow: SqlAlchemyUnitOfWork = Depends(get_unit_of_work),
) -> ListModelLeaseProviderFailuresUseCase:
    """Dependency provider for ListModelLeaseProviderFailuresUseCase."""
    return ListModelLeaseProviderFailuresUseCase(uow)
