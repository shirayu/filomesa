"""Administrator-only application build and compatibility version API."""

from fastapi import APIRouter, Depends

from filomesa.domain.value_objects.durable_runtime_contract import RuntimeContractVersion
from filomesa.domain.value_objects.llama_swap_version import LLAMA_SWAP_MINIMUM_SUPPORTED_VERSION
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.domain.value_objects.workflow_definition_models import LATEST_WORKFLOW_SCHEMA_VERSION
from filomesa.infrastructure.database.connection import DatabaseManager
from filomesa.infrastructure.database.runtime_diagnostics import RuntimeDatabaseInfo, read_runtime_database_info
from filomesa.infrastructure.project_info import ProjectInfo
from filomesa.presentation.constants import APIPrefix, APIRoute, APITag
from filomesa.presentation.dependencies.admin_usecase_dependencies import get_check_release_update_usecase
from filomesa.presentation.dependencies.auth_dependencies import AccessControl
from filomesa.presentation.dependencies.infrastructure_dependencies import get_database_manager
from filomesa.presentation.schemas.responses.user_setting_export import UserSettingExportSchemaVersion
from filomesa.presentation.schemas.responses.version_info import (
    BuildVersionInfo,
    DatabaseInfo,
    DatabaseInfoAvailability,
    DatabaseMigrationInfo,
    ExternalCompatibilityVersions,
    InternalCompatibilityVersions,
    PortableCompatibilityVersions,
    ReleaseUpdateInfo,
    VersionInfoResponse,
)
from filomesa.usecase.export.portable_document import ExportFormatVersion
from filomesa.usecase.release_update import CheckReleaseUpdateUseCase

router = APIRouter(prefix=f"{APIPrefix.API}/admin", tags=[APITag.ADMIN])


@router.get(
    APIRoute.ADMIN_VERSION_INFO,
    response_model=VersionInfoResponse,
    dependencies=[Depends(AccessControl(permit={UserRole.ADMIN}))],
)
async def get_version_info(
    release_update: CheckReleaseUpdateUseCase = Depends(get_check_release_update_usecase),
    database_manager: DatabaseManager = Depends(get_database_manager),
) -> VersionInfoResponse:
    """Return current build and compatibility versions for administrators."""
    project_info = ProjectInfo.load_from_pyproject()
    release_update_info = await release_update.execute(project_info.version)
    database_info = await read_runtime_database_info(database_manager)
    return VersionInfoResponse(
        build=BuildVersionInfo(
            application_version=project_info.version,
            source_revision=project_info.source_revision,
        ),
        release_update=ReleaseUpdateInfo(**release_update_info.model_dump()),
        internal=InternalCompatibilityVersions(
            runtime_contract_version=RuntimeContractVersion.V1,
            workflow_schema_version=LATEST_WORKFLOW_SCHEMA_VERSION,
        ),
        portable=PortableCompatibilityVersions(
            chat_export_format_versions=list(ExportFormatVersion),
            user_settings_export_schema_version=UserSettingExportSchemaVersion.V3,
        ),
        external=ExternalCompatibilityVersions(
            llama_swap_minimum_supported_version=LLAMA_SWAP_MINIMUM_SUPPORTED_VERSION,
        ),
        database=_database_info(database_info),
    )


def _database_info(info: RuntimeDatabaseInfo | None) -> DatabaseInfo:
    if info is None:
        return DatabaseInfo(availability=DatabaseInfoAvailability.UNAVAILABLE, engine_version=None, migration=None)
    return DatabaseInfo(
        availability=DatabaseInfoAvailability.AVAILABLE,
        engine_version=info.engine_version,
        migration=DatabaseMigrationInfo(
            status=info.migration.status,
            expected_head=info.migration.expected_head,
            current_revisions=list(info.migration.current_revisions),
        ),
    )
