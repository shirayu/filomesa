"""Model lease API endpoints.

The authenticated user's ID always comes from ``get_current_user``; request
bodies never carry a user identity. The generated API schema and model-lease
presentation tests own the API and error contract.
"""

from fastapi import APIRouter, Depends, Query

from filomesa.domain.entities.user import User
from filomesa.domain.value_objects.identifiers import WireModelId
from filomesa.domain.value_objects.model_lease import ModelLeaseId, ModelLeaseOwnerId
from filomesa.presentation.api.auth import get_current_user
from filomesa.presentation.constants import APIPrefix, APIRoute, APITag
from filomesa.presentation.dependencies.usecase_dependencies import (
    get_acquire_model_lease_usecase,
    get_list_model_lease_provider_failures_usecase,
    get_list_model_leases_usecase,
    get_release_all_model_leases_usecase,
    get_release_model_lease_usecase,
    get_renew_model_lease_usecase,
)
from filomesa.presentation.model_identifier import parse_model_identifier
from filomesa.presentation.schemas.error import MODEL_LEASE_ENDPOINT_RESPONSES
from filomesa.presentation.schemas.requests.model_lease import AcquireModelLeaseRequest, ReleaseAllModelLeasesRequest
from filomesa.presentation.schemas.responses.model_lease import (
    ListModelLeaseProviderFailuresResponse,
    ListModelLeasesResponse,
    ModelLeaseControlResponse,
    ModelLeaseProviderFailureResponse,
    ModelLeaseResponse,
    ReleaseAllModelLeasesResponse,
    ReleaseModelLeaseResponse,
)
from filomesa.usecase.model_lease import (
    AcquireModelLeaseUseCase,
    AcquireModelLeaseUseCaseRequest,
    ListModelLeaseProviderFailuresUseCase,
    ListModelLeaseProviderFailuresUseCaseRequest,
    ListModelLeasesUseCase,
    ListModelLeasesUseCaseRequest,
    ReleaseAllModelLeasesUseCase,
    ReleaseAllModelLeasesUseCaseRequest,
    ReleaseModelLeaseUseCase,
    ReleaseModelLeaseUseCaseRequest,
    RenewModelLeaseUseCase,
    RenewModelLeaseUseCaseRequest,
)

router = APIRouter(prefix=APIPrefix.API, tags=[APITag.MODEL_LEASE])


@router.get(
    APIRoute.MODEL_LEASES,
    response_model=ListModelLeasesResponse,
    responses=MODEL_LEASE_ENDPOINT_RESPONSES,
)
async def list_model_leases(
    current_user: User = Depends(get_current_user),
    usecase: ListModelLeasesUseCase = Depends(get_list_model_leases_usecase),
    model_id: WireModelId | None = None,
) -> ListModelLeasesResponse:
    """List the authenticated user's active model leases."""
    assert current_user.id is not None
    request = ListModelLeasesUseCaseRequest(
        user_id=current_user.id,
        model_identifier=parse_model_identifier(model_id, field_name="model_id") if model_id is not None else None,
    )
    result = await usecase.execute(request)
    return ListModelLeasesResponse(
        leases=[ModelLeaseResponse.from_lease(lease) for lease in result.leases],
        controls=[ModelLeaseControlResponse.from_control(control) for control in result.controls],
    )


@router.get(
    APIRoute.MODEL_LEASE_PROVIDER_FAILURES,
    response_model=ListModelLeaseProviderFailuresResponse,
    responses=MODEL_LEASE_ENDPOINT_RESPONSES,
)
async def list_model_lease_provider_failures(
    current_user: User = Depends(get_current_user),
    usecase: ListModelLeaseProviderFailuresUseCase = Depends(get_list_model_lease_provider_failures_usecase),
) -> ListModelLeaseProviderFailuresResponse:
    """List the current provider-control failure projection, independent of lease active/expired state."""
    assert current_user.id is not None
    result = await usecase.execute(ListModelLeaseProviderFailuresUseCaseRequest())
    return ListModelLeaseProviderFailuresResponse(
        failures=[ModelLeaseProviderFailureResponse.from_failure(failure) for failure in result.failures]
    )


@router.post(
    APIRoute.MODEL_LEASES,
    response_model=ModelLeaseResponse,
    responses=MODEL_LEASE_ENDPOINT_RESPONSES,
)
async def acquire_model_lease(
    request: AcquireModelLeaseRequest,
    current_user: User = Depends(get_current_user),
    usecase: AcquireModelLeaseUseCase = Depends(get_acquire_model_lease_usecase),
) -> ModelLeaseResponse:
    """Acquire or reacquire a model lease for the authenticated user."""
    assert current_user.id is not None
    usecase_request = AcquireModelLeaseUseCaseRequest(
        user_id=current_user.id,
        model_identifier=parse_model_identifier(request.model_id, field_name="model_id"),
        owner_id=request.owner_id,
        command_id=request.command_id,
        expected_control_revision=request.expected_control_revision,
    )
    result = await usecase.execute(usecase_request)
    return ModelLeaseResponse.from_lease(result.lease)


@router.patch(
    APIRoute.MODEL_LEASE_RENEW,
    response_model=ModelLeaseResponse,
    responses=MODEL_LEASE_ENDPOINT_RESPONSES,
)
async def renew_model_lease(
    lease_id: ModelLeaseId,
    model_id: WireModelId = Query(description="Public model reference the lease was issued for"),
    owner_id: ModelLeaseOwnerId = Query(description="Opaque frontend runtime owner identifier"),
    current_user: User = Depends(get_current_user),
    usecase: RenewModelLeaseUseCase = Depends(get_renew_model_lease_usecase),
) -> ModelLeaseResponse:
    """Renew a matching, currently active model lease."""
    assert current_user.id is not None
    usecase_request = RenewModelLeaseUseCaseRequest(
        user_id=current_user.id,
        lease_id=lease_id,
        model_identifier=parse_model_identifier(model_id, field_name="model_id"),
        owner_id=owner_id,
    )
    result = await usecase.execute(usecase_request)
    return ModelLeaseResponse.from_lease(result.lease)


@router.delete(
    APIRoute.MODEL_LEASE_BY_ID,
    response_model=ReleaseModelLeaseResponse,
    responses=MODEL_LEASE_ENDPOINT_RESPONSES,
)
async def release_model_lease(
    lease_id: ModelLeaseId,
    model_id: WireModelId = Query(description="Public model reference the lease was issued for"),
    owner_id: ModelLeaseOwnerId = Query(description="Opaque frontend runtime owner identifier"),
    current_user: User = Depends(get_current_user),
    usecase: ReleaseModelLeaseUseCase = Depends(get_release_model_lease_usecase),
) -> ReleaseModelLeaseResponse:
    """Best-effort release of a matching model lease; stale requests are no-ops."""
    assert current_user.id is not None
    usecase_request = ReleaseModelLeaseUseCaseRequest(
        user_id=current_user.id,
        lease_id=lease_id,
        model_identifier=parse_model_identifier(model_id, field_name="model_id"),
        owner_id=owner_id,
    )
    result = await usecase.execute(usecase_request)
    return ReleaseModelLeaseResponse(released=result.released)


@router.delete(
    APIRoute.MODEL_LEASE_RELEASE_ALL,
    response_model=ReleaseAllModelLeasesResponse,
    responses=MODEL_LEASE_ENDPOINT_RESPONSES,
)
async def release_all_model_leases(
    request: ReleaseAllModelLeasesRequest,
    current_user: User = Depends(get_current_user),
    usecase: ReleaseAllModelLeasesUseCase = Depends(get_release_all_model_leases_usecase),
) -> ReleaseAllModelLeasesResponse:
    """Conditionally release every active owner lease for one model."""
    assert current_user.id is not None
    result = await usecase.execute(
        ReleaseAllModelLeasesUseCaseRequest(
            user_id=current_user.id,
            model_identifier=parse_model_identifier(request.model_id, field_name="model_id"),
            expected_control_revision=request.expected_control_revision,
        )
    )
    return ReleaseAllModelLeasesResponse(
        model_id=result.control.model_id,
        released_count=result.released_count,
        control_revision=result.control.control_revision,
    )
