"""Setup-only API surface: status and one-shot completion."""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, Request

from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.password_service import PasswordDomainService
from filomesa.presentation.api.setup_origin import verify_setup_same_origin
from filomesa.presentation.schemas.error import ErrorResponse
from filomesa.presentation.schemas.requests.setup import CompleteSetupRequest
from filomesa.presentation.schemas.responses.setup import CompleteSetupResponse, SetupStatusResponse
from filomesa.presentation.setup_server.dependencies import get_setup_password_service, get_setup_unit_of_work
from filomesa.usecase.setup.complete_setup import CompleteSetupUseCase, CompleteSetupUseCaseRequest
from filomesa.usecase.setup.get_status import GetSetupStatusUseCase, GetSetupStatusUseCaseRequest

router = APIRouter(prefix="/setup", tags=["setup"])


@router.get("/status", response_model=SetupStatusResponse)
async def get_setup_status(
    uow: UnitOfWorkInterface = Depends(get_setup_unit_of_work),
) -> SetupStatusResponse:
    """Return only the installation status; never claim existence or attempts."""
    result = await GetSetupStatusUseCase(uow).execute(GetSetupStatusUseCaseRequest())
    return SetupStatusResponse(installation_status=result.installation_status)


@router.post(
    "/complete",
    response_model=CompleteSetupResponse,
    responses={403: {"model": ErrorResponse}, 409: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
    dependencies=[Depends(verify_setup_same_origin)],
)
async def post_setup_complete(
    request: CompleteSetupRequest,
    http_request: Request,
    background_tasks: BackgroundTasks,
    uow: UnitOfWorkInterface = Depends(get_setup_unit_of_work),
    password_service: PasswordDomainService = Depends(get_setup_password_service),
) -> CompleteSetupResponse:
    """Complete setup: create the first admin and finish installation atomically.

    The graceful-shutdown signal is scheduled as a BackgroundTask so it only
    runs after the success response has been fully sent to the caller; this
    keeps commit -> HTTP success -> shutdown-signal as one fixed event order.
    """
    use_case = CompleteSetupUseCase(uow, password_service)
    result = await use_case.execute(
        CompleteSetupUseCaseRequest(
            claim_generation=request.claim_generation,
            claim_token=request.claim_token,
            admin_username=request.admin_username,
            admin_email=request.admin_email,
            admin_password=request.admin_password,
        )
    )
    http_request.app.state.setup_completed = True
    background_tasks.add_task(_signal_graceful_shutdown, http_request)
    return CompleteSetupResponse(admin_username=result.admin_username)


async def _signal_graceful_shutdown(request: Request) -> None:
    """Ask the running uvicorn server to stop after a successful completion."""
    server = getattr(request.app.state, "uvicorn_server", None)
    if server is not None:
        server.should_exit = True


__all__ = ["router"]
