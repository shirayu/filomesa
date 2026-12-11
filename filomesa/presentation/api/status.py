from datetime import datetime

from fastapi import APIRouter, Depends

from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.infrastructure.database.connection import DatabaseManager
from filomesa.infrastructure.database.runtime_diagnostics import probe_runtime_database_connection
from filomesa.presentation.constants import APIPrefix, APIRoute, APITag
from filomesa.presentation.dependencies.auth_dependencies import AccessControl
from filomesa.presentation.dependencies.infrastructure_dependencies import get_database_manager
from filomesa.presentation.dependencies.media_dependencies import get_storage_service
from filomesa.presentation.schemas.responses.status import (
    DatabaseStatus,
    StatusResponse,
    StorageStatus,
)

router = APIRouter(prefix=APIPrefix.API, tags=[APITag.STATUS])


async def _build_status_response(
    database_manager: DatabaseManager,
    storage_service: MediaStorageInterface,
) -> StatusResponse:
    """Build the status response."""
    database_health = await probe_runtime_database_connection(database_manager)
    storage_health = await storage_service.check_health()

    database_status = DatabaseStatus(connected=database_health, health="ok" if database_health else "error")
    storage_status = StorageStatus(connected=storage_health, health="ok" if storage_health else "error")

    overall_status = "healthy" if (database_health and storage_health) else "unhealthy"

    return StatusResponse(
        status=overall_status,
        database=database_status,
        storage=storage_status,
        timestamp=datetime.now(),
    )


@router.get(
    APIRoute.STATUS,
    response_model=StatusResponse,
    dependencies=[Depends(AccessControl(permit={UserRole.ADMIN}))],
)
async def get_status(
    database_manager: DatabaseManager = Depends(get_database_manager),
    storage_service: MediaStorageInterface = Depends(get_storage_service),
) -> StatusResponse:
    """Get system status including database and storage health for administrators."""
    return await _build_status_response(database_manager, storage_service)
