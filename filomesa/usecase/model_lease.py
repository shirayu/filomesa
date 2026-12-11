"""Use cases for the backend-owned model lease resource."""

from typing import NoReturn

from filomesa.domain.errors.codes import DatabaseErrorCode, ProviderErrorCode, ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.model_lease_uow import (
    AcquireModelLeaseUnitOfWorkInterface,
    ListModelLeaseUnitOfWorkInterface,
    ProviderFailureModelLeaseUnitOfWorkInterface,
    ReleaseAllModelLeasesUnitOfWorkInterface,
    ReleaseModelLeaseUnitOfWorkInterface,
    RenewModelLeaseUnitOfWorkInterface,
)
from filomesa.domain.value_objects.identifiers import UserId
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.model_lease import (
    ModelLease,
    ModelLeaseCommandId,
    ModelLeaseControl,
    ModelLeaseControlRevision,
    ModelLeaseErrorKind,
    ModelLeaseId,
    ModelLeaseOwnerId,
    ModelLeaseProviderFailure,
)
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse


class AcquireModelLeaseUseCaseRequest(UseCaseRequest):
    """Authenticated request to acquire or reacquire one model lease."""

    user_id: UserId
    model_identifier: ModelIdentifier
    owner_id: ModelLeaseOwnerId
    command_id: ModelLeaseCommandId
    expected_control_revision: ModelLeaseControlRevision | None = None


class AcquireModelLeaseUseCaseResponse(UseCaseResponse):
    """Lease returned by an acquire command, including its server expiry."""

    lease: ModelLease


class RenewModelLeaseUseCaseRequest(UseCaseRequest):
    """Authenticated request to renew one owner-scoped lease."""

    user_id: UserId
    lease_id: ModelLeaseId
    model_identifier: ModelIdentifier
    owner_id: ModelLeaseOwnerId


class RenewModelLeaseUseCaseResponse(UseCaseResponse):
    """Renewed lease projection."""

    lease: ModelLease


class ReleaseModelLeaseUseCaseRequest(UseCaseRequest):
    """Authenticated best-effort release request."""

    user_id: UserId
    lease_id: ModelLeaseId
    model_identifier: ModelIdentifier
    owner_id: ModelLeaseOwnerId


class ReleaseModelLeaseUseCaseResponse(UseCaseResponse):
    """Whether this request released the current matching lease."""

    released: bool


class ListModelLeasesUseCaseRequest(UseCaseRequest):
    """Authenticated request for the current user's active lease projection."""

    user_id: UserId
    model_identifier: ModelIdentifier | None = None


class ListModelLeasesUseCaseResponse(UseCaseResponse):
    """Active leases owned by the authenticated user."""

    leases: list[ModelLease]
    controls: list[ModelLeaseControl]


class ReleaseAllModelLeasesUseCaseRequest(UseCaseRequest):
    """Conditional request to release every owner lease for one model."""

    user_id: UserId
    model_identifier: ModelIdentifier
    expected_control_revision: ModelLeaseControlRevision


class ReleaseAllModelLeasesUseCaseResponse(UseCaseResponse):
    """Result of a successful all-owner release command."""

    released_count: int
    control: ModelLeaseControl


class AcquireModelLeaseUseCase(BaseUseCase[AcquireModelLeaseUseCaseRequest, AcquireModelLeaseUseCaseResponse]):
    """Acquire a lease under the model-scoped transaction coordination key."""

    def __init__(self, uow: AcquireModelLeaseUnitOfWorkInterface) -> None:
        self._uow = uow

    async def execute(self, request: AcquireModelLeaseUseCaseRequest) -> AcquireModelLeaseUseCaseResponse:
        async with self._uow:
            async with self._uow.model_lease_coordination.lock(request.model_identifier):
                lease = await self._uow.model_lease_acquire.acquire(
                    user_id=request.user_id,
                    owner_id=request.owner_id,
                    model_identifier=request.model_identifier,
                    command_id=request.command_id,
                    expected_control_revision=request.expected_control_revision,
                )
                await self._uow.commit()
        return AcquireModelLeaseUseCaseResponse(lease=lease)


class RenewModelLeaseUseCase(BaseUseCase[RenewModelLeaseUseCaseRequest, RenewModelLeaseUseCaseResponse]):
    """Extend only a matching, currently active lease."""

    def __init__(self, uow: RenewModelLeaseUnitOfWorkInterface) -> None:
        self._uow = uow

    async def execute(self, request: RenewModelLeaseUseCaseRequest) -> RenewModelLeaseUseCaseResponse:
        async with self._uow:
            async with self._uow.model_lease_coordination.lock(request.model_identifier):
                current = _require_matching_lease(
                    await self._uow.model_lease_query.get_by_lease_id(request.lease_id),
                    request.user_id,
                    request.owner_id,
                    request.model_identifier,
                )
                now = await self._uow.model_lease_query.get_db_now()
                if not current.is_active_at(now):
                    _raise_lease_error(ModelLeaseErrorKind.LEASE_EXPIRED)
                renewed = await self._uow.model_lease_renew.renew(
                    lease_id=request.lease_id,
                    user_id=request.user_id,
                    owner_id=request.owner_id,
                    model_identifier=request.model_identifier,
                )
                if renewed is None:
                    _raise_lease_error(ModelLeaseErrorKind.LEASE_EXPIRED)
                await self._uow.commit()
        return RenewModelLeaseUseCaseResponse(lease=renewed)


class ReleaseModelLeaseUseCase(BaseUseCase[ReleaseModelLeaseUseCaseRequest, ReleaseModelLeaseUseCaseResponse]):
    """Release only the current matching lease; stale commands are no-ops."""

    def __init__(self, uow: ReleaseModelLeaseUnitOfWorkInterface) -> None:
        self._uow = uow

    async def execute(self, request: ReleaseModelLeaseUseCaseRequest) -> ReleaseModelLeaseUseCaseResponse:
        async with self._uow:
            async with self._uow.model_lease_coordination.lock(request.model_identifier):
                released = await self._uow.model_lease_release.release(
                    lease_id=request.lease_id,
                    user_id=request.user_id,
                    owner_id=request.owner_id,
                    model_identifier=request.model_identifier,
                )
                await self._uow.commit()
        return ReleaseModelLeaseUseCaseResponse(released=released)


class ListModelLeasesUseCase(BaseUseCase[ListModelLeasesUseCaseRequest, ListModelLeasesUseCaseResponse]):
    """List active leases from the database clock projection."""

    def __init__(self, uow: ListModelLeaseUnitOfWorkInterface) -> None:
        self._uow = uow

    async def execute(self, request: ListModelLeasesUseCaseRequest) -> ListModelLeasesUseCaseResponse:
        async with self._uow:
            projection = await self._uow.model_lease_list.list_projection(
                user_id=request.user_id,
                model_identifier=request.model_identifier,
            )
        return ListModelLeasesUseCaseResponse(leases=projection.leases, controls=projection.controls)


class ReleaseAllModelLeasesUseCase(
    BaseUseCase[ReleaseAllModelLeasesUseCaseRequest, ReleaseAllModelLeasesUseCaseResponse]
):
    """Advance the model control fence and release all matching owner leases atomically."""

    def __init__(self, uow: ReleaseAllModelLeasesUnitOfWorkInterface) -> None:
        self._uow = uow

    async def execute(self, request: ReleaseAllModelLeasesUseCaseRequest) -> ReleaseAllModelLeasesUseCaseResponse:
        async with self._uow:
            async with self._uow.model_lease_coordination.lock(request.model_identifier):
                released_count, control = await self._uow.model_lease_release_all.release_all(
                    user_id=request.user_id,
                    model_identifier=request.model_identifier,
                    expected_control_revision=request.expected_control_revision,
                )
                await self._uow.commit()
        return ReleaseAllModelLeasesUseCaseResponse(released_count=released_count, control=control)


class ListModelLeaseProviderFailuresUseCaseRequest(UseCaseRequest):
    """Authenticated request for the current provider-control failure projection."""


class ListModelLeaseProviderFailuresUseCaseResponse(UseCaseResponse):
    """Provider-control failure projection, kept independent of lease active/expired state."""

    failures: list[ModelLeaseProviderFailure]


class ListModelLeaseProviderFailuresUseCase(
    BaseUseCase[ListModelLeaseProviderFailuresUseCaseRequest, ListModelLeaseProviderFailuresUseCaseResponse]
):
    """Project the most recent provider-control outcome per model.

    Per runtime-contract.json ``provider_failure``, this state is scoped to
    one model's most recent provider call and never extends or substitutes
    for that model's lease expiry.
    """

    def __init__(self, uow: ProviderFailureModelLeaseUnitOfWorkInterface) -> None:
        self._uow = uow

    async def execute(
        self, request: ListModelLeaseProviderFailuresUseCaseRequest
    ) -> ListModelLeaseProviderFailuresUseCaseResponse:
        del request
        async with self._uow:
            failures = await self._uow.model_lease_provider_failure.list_failures()
        return ListModelLeaseProviderFailuresUseCaseResponse(failures=failures)


def _require_matching_lease(
    lease: ModelLease | None,
    user_id: UserId,
    owner_id: ModelLeaseOwnerId,
    model_identifier: ModelIdentifier,
) -> ModelLease:
    if lease is None:
        _raise_lease_error(ModelLeaseErrorKind.LEASE_NOT_FOUND)
    if lease.user_id != user_id or lease.owner_id != owner_id or lease.model_identifier != model_identifier:
        _raise_lease_error(ModelLeaseErrorKind.LEASE_NOT_OWNED)
    return lease


def _raise_lease_error(kind: ModelLeaseErrorKind) -> NoReturn:
    error_code = {
        ModelLeaseErrorKind.LEASE_NOT_FOUND: ServerErrorCode.NOT_FOUND,
        ModelLeaseErrorKind.LEASE_EXPIRED: ServerErrorCode.NOT_FOUND,
        ModelLeaseErrorKind.LEASE_NOT_OWNED: ServerErrorCode.NOT_FOUND,
        ModelLeaseErrorKind.CONTROL_REVISION_CONFLICT: ServerErrorCode.MODEL_LEASE_CONTROL_REVISION_CONFLICT,
        ModelLeaseErrorKind.COORDINATION_TIMEOUT: DatabaseErrorCode.QUERY_ERROR,
        ModelLeaseErrorKind.MODEL_MANAGEMENT_UNAVAILABLE: ProviderErrorCode.MANAGEMENT_NOT_SUPPORTED,
    }[kind]
    raise AppException(error_code, context={"lease_error": kind.value})


__all__ = [
    "AcquireModelLeaseUseCase",
    "AcquireModelLeaseUseCaseRequest",
    "AcquireModelLeaseUseCaseResponse",
    "ListModelLeaseProviderFailuresUseCase",
    "ListModelLeaseProviderFailuresUseCaseRequest",
    "ListModelLeaseProviderFailuresUseCaseResponse",
    "ListModelLeasesUseCase",
    "ListModelLeasesUseCaseRequest",
    "ListModelLeasesUseCaseResponse",
    "ReleaseModelLeaseUseCase",
    "ReleaseModelLeaseUseCaseRequest",
    "ReleaseModelLeaseUseCaseResponse",
    "ReleaseAllModelLeasesUseCase",
    "ReleaseAllModelLeasesUseCaseRequest",
    "ReleaseAllModelLeasesUseCaseResponse",
    "RenewModelLeaseUseCase",
    "RenewModelLeaseUseCaseRequest",
    "RenewModelLeaseUseCaseResponse",
]
