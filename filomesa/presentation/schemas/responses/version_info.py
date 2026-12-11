"""Administrator-facing build and compatibility version information."""

from enum import StrEnum

from pydantic import BaseModel, HttpUrl

from filomesa.domain.value_objects.durable_runtime_contract import RuntimeContractVersion
from filomesa.domain.value_objects.llama_swap_version import LlamaSwapVersionText
from filomesa.domain.value_objects.release_update import ReleaseUpdateStatus
from filomesa.domain.value_objects.workflow_definition_models import WorkflowSchemaVersion
from filomesa.infrastructure.database.migrations import MigrationHeadStatus, MigrationRevision
from filomesa.presentation.schemas.responses.user_setting_export import UserSettingExportSchemaVersion
from filomesa.usecase.export.portable_document import ExportFormatVersion


class BuildVersionInfo(BaseModel):
    """Identity of the installed application build."""

    application_version: str
    source_revision: str


class ReleaseUpdateInfo(BaseModel):
    """Availability of a newer stable application release."""

    status: ReleaseUpdateStatus
    current_version: str
    latest_stable_version: str | None = None
    release_url: HttpUrl | None = None


class InternalCompatibilityVersions(BaseModel):
    """Versions used by application clients and internal protocols."""

    runtime_contract_version: RuntimeContractVersion
    workflow_schema_version: WorkflowSchemaVersion


class PortableCompatibilityVersions(BaseModel):
    """Versions of documents that users can export and import."""

    chat_export_format_versions: list[ExportFormatVersion]
    user_settings_export_schema_version: UserSettingExportSchemaVersion


class ExternalCompatibilityVersions(BaseModel):
    """Minimum versions of external services the application supports.

    These are application-level floors, not the versions of connected providers.
    """

    llama_swap_minimum_supported_version: LlamaSwapVersionText


class DatabaseInfoAvailability(StrEnum):
    """Whether the database section could be read."""

    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"


class DatabaseMigrationInfo(BaseModel):
    """Applied schema revisions compared with the head this application expects."""

    status: MigrationHeadStatus
    expected_head: MigrationRevision
    current_revisions: list[MigrationRevision]


class DatabaseInfo(BaseModel):
    """Database engine version and schema revision, independent of each other.

    `engine_version` and `migration` are null when `availability` is unavailable.
    """

    availability: DatabaseInfoAvailability
    engine_version: str | None
    migration: DatabaseMigrationInfo | None


class VersionInfoResponse(BaseModel):
    """Build identity and compatibility versions grouped by their purpose."""

    build: BuildVersionInfo
    release_update: ReleaseUpdateInfo
    internal: InternalCompatibilityVersions
    portable: PortableCompatibilityVersions
    external: ExternalCompatibilityVersions
    database: DatabaseInfo
