"""Authenticated asynchronous whole-account export job API."""

from uuid import uuid4

from fastapi import Depends, Query, Response, status

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import ChatErrorCode, ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.durable_runtime_contract import RuntimeEndpointId
from filomesa.domain.value_objects.export_job import ExportJobRecord, ExportJobStatus
from filomesa.domain.value_objects.identifiers import ExportJobId
from filomesa.infrastructure.config.settings import Settings
from filomesa.presentation.api.auth import get_current_user
from filomesa.presentation.constants import APIPrefix, APIRoute, APITag
from filomesa.presentation.dependencies.export_dependencies import (
    get_export_job_cancel_usecase,
    get_export_job_create_usecase,
    get_export_job_delete_usecase,
    get_export_job_download_usecase,
    get_export_job_list_usecase,
    get_export_job_runner,
    get_export_job_status_usecase,
)
from filomesa.presentation.dependencies.infrastructure_dependencies import get_settings
from filomesa.presentation.dependencies.media_dependencies import get_storage_service
from filomesa.presentation.export_job_runner import ExportJobRunner
from filomesa.presentation.runtime_route_registration import RuntimeAPIRouter
from filomesa.presentation.schemas.error import ErrorResponse
from filomesa.presentation.schemas.export import (
    ExportJobCreatedResponse,
    ExportJobListResponse,
    ExportJobStatusResponse,
)
from filomesa.usecase.export.create_export_job import CreateExportJobUseCase
from filomesa.usecase.export.export_job_state import CancelExportJobUseCase, DeleteExportJobUseCase, GetExportJobUseCase

router = RuntimeAPIRouter(prefix=APIPrefix.API, tags=[APITag.SESSION])


def _status_response(job: ExportJobRecord) -> ExportJobStatusResponse:
    return ExportJobStatusResponse(
        job_id=job.id,
        status=job.status,
        created_at=job.created_at,
        completed_at=job.completed_at,
        expires_at=job.expires_at,
        error=job.error,
    )


@router.runtime_endpoint(
    RuntimeEndpointId.EXPORT_JOB_LIST,
    response_model=ExportJobListResponse,
    responses={401: {"model": ErrorResponse}, 500: {"model": ErrorResponse}},
)
async def list_export_jobs(
    offset: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    usecase: GetExportJobUseCase = Depends(get_export_job_list_usecase),
) -> ExportJobListResponse:
    assert current_user.id is not None
    jobs, next_offset, total_count = await usecase.list_jobs(user_id=current_user.id, offset=offset, limit=limit)
    return ExportJobListResponse(
        items=[_status_response(job) for job in jobs],
        next_offset=next_offset,
        total_count=total_count,
    )


@router.runtime_endpoint(
    RuntimeEndpointId.EXPORT_JOB_CREATE,
    status_code=status.HTTP_202_ACCEPTED,
    response_model=ExportJobCreatedResponse,
    responses={401: {"model": ErrorResponse}, 409: {"model": ErrorResponse}, 500: {"model": ErrorResponse}},
)
async def create_export_job(
    current_user: User = Depends(get_current_user),
    usecase: CreateExportJobUseCase = Depends(get_export_job_create_usecase),
    runner: ExportJobRunner = Depends(get_export_job_runner),
) -> ExportJobCreatedResponse:
    assert current_user.id is not None
    created = await usecase.execute(user_id=current_user.id, job_id=uuid4())
    try:
        runner.submit_export(job_id=created.id, user_id=current_user.id)
    except AppException as error:
        await usecase.fail_dispatch(created.id)
        raise AppException(ServerErrorCode.INTERNAL_ERROR, "Export job could not be dispatched") from error
    return ExportJobCreatedResponse(job_id=created.id, status=created.status, created_at=created.created_at)


@router.runtime_endpoint(
    RuntimeEndpointId.EXPORT_JOB_STATUS,
    response_model=ExportJobStatusResponse,
    responses={404: {"model": ErrorResponse}, 500: {"model": ErrorResponse}},
)
async def get_export_job_status(
    job_id: ExportJobId,
    current_user: User = Depends(get_current_user),
    usecase: GetExportJobUseCase = Depends(get_export_job_status_usecase),
    settings: Settings = Depends(get_settings),
) -> ExportJobStatusResponse:
    assert current_user.id is not None
    job = await usecase.get_status(
        job_id=job_id,
        user_id=current_user.id,
        stale_after_seconds=settings.maintenance.export_job_stale_after_seconds,
    )
    if job is None:
        raise AppException(ChatErrorCode.SESSION_NOT_FOUND, "Export job not found")
    return _status_response(job)


@router.runtime_endpoint(
    RuntimeEndpointId.EXPORT_JOB_CANCEL,
    response_model=ExportJobStatusResponse,
    responses={
        202: {"model": ExportJobStatusResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        500: {"model": ErrorResponse},
    },
)
async def cancel_export_job(
    job_id: ExportJobId,
    current_user: User = Depends(get_current_user),
    usecase: CancelExportJobUseCase = Depends(get_export_job_cancel_usecase),
) -> Response:
    assert current_user.id is not None
    result = await usecase.execute(job_id=job_id, user_id=current_user.id)
    if result is None:
        raise AppException(ChatErrorCode.SESSION_NOT_FOUND, "Export job not found")
    job, accepted = result
    response = _status_response(job)
    return Response(
        content=response.model_dump_json(),
        media_type="application/json",
        status_code=status.HTTP_202_ACCEPTED if accepted else status.HTTP_200_OK,
    )


@router.runtime_endpoint(
    RuntimeEndpointId.EXPORT_JOB_DELETE,
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    responses={404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}, 500: {"model": ErrorResponse}},
)
async def delete_export_job(
    job_id: ExportJobId,
    current_user: User = Depends(get_current_user),
    usecase: DeleteExportJobUseCase = Depends(get_export_job_delete_usecase),
) -> Response:
    assert current_user.id is not None
    deleted = await usecase.execute(job_id=job_id, user_id=current_user.id)
    if deleted is None or deleted is False:
        raise AppException(ChatErrorCode.SESSION_NOT_FOUND, "Export job not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    APIRoute.EXPORT_JOB_DOWNLOAD,
    response_model=None,
    responses={404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}, 500: {"model": ErrorResponse}},
)
async def download_export_job(
    job_id: ExportJobId,
    current_user: User = Depends(get_current_user),
    usecase: GetExportJobUseCase = Depends(get_export_job_download_usecase),
    storage: MediaStorageInterface = Depends(get_storage_service),
) -> Response:
    assert current_user.id is not None
    job = await usecase.get_download(job_id=job_id, user_id=current_user.id)
    if job is None:
        raise AppException(ChatErrorCode.SESSION_NOT_FOUND, "Export job not found")
    if job.status is not ExportJobStatus.DONE or job.storage_key is None:
        raise AppException(ChatErrorCode.SESSION_REVISION_CONFLICT, "Export job is not ready for download")
    storage_key = job.storage_key
    try:
        archive = await storage.get(storage_key)
    except Exception as error:
        raise AppException(ServerErrorCode.INTERNAL_ERROR, "Export archive could not be read") from error
    return Response(
        content=archive,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="export-all-{job_id}.zip"'},
    )
