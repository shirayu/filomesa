"""Export use-case dependency providers."""

from collections.abc import Callable

from fastapi import Depends, Request

from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.image_transformer import ImageTransformerInterface
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.infrastructure.config.models import Settings
from filomesa.presentation.dependencies.infrastructure_dependencies import (
    get_background_runtime_write_unit_of_work_factory,
    get_public_runtime_write_unit_of_work,
    get_settings,
    get_unit_of_work,
)
from filomesa.presentation.dependencies.media_dependencies import get_image_transformer, get_storage_service
from filomesa.presentation.export_job_runner import ExportJobRunner
from filomesa.usecase.export.create_export_job import CreateExportJobUseCase
from filomesa.usecase.export.export_chat_with_media import ExportChatWithMediaUseCase
from filomesa.usecase.export.export_job_state import (
    CancelExportJobUseCase,
    DeleteExportJobUseCase,
    ExportJobStateUseCase,
    GetExportJobUseCase,
)
from filomesa.usecase.export.export_temporary_chat import ExportTemporaryChatUseCase
from filomesa.usecase.export.import_chat_archive import ArchiveLimits
from filomesa.usecase.export.import_chat_with_media import ImportChatWithMediaUseCase
from filomesa.usecase.export.import_temporary_chat_with_media import ImportTemporaryChatWithMediaUseCase


def get_export_chat_with_media_usecase(
    storage: MediaStorageInterface = Depends(get_storage_service),
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
) -> ExportChatWithMediaUseCase:
    """Dependency provider for ExportChatWithMediaUseCase."""
    return ExportChatWithMediaUseCase(storage, uow)


def get_export_job_create_usecase(
    uow: UnitOfWorkInterface = Depends(get_public_runtime_write_unit_of_work),
) -> CreateExportJobUseCase:
    return CreateExportJobUseCase(uow)


def get_export_job_runtime_uow(
    unit_of_work: UnitOfWorkInterface = Depends(get_public_runtime_write_unit_of_work),
) -> UnitOfWorkInterface:
    return unit_of_work


def get_export_job_status_usecase(
    unit_of_work: UnitOfWorkInterface = Depends(get_public_runtime_write_unit_of_work),
) -> GetExportJobUseCase:
    return GetExportJobUseCase(unit_of_work)


def get_export_job_list_usecase(
    unit_of_work: UnitOfWorkInterface = Depends(get_unit_of_work),
) -> GetExportJobUseCase:
    return GetExportJobUseCase(unit_of_work)


def get_export_job_cancel_usecase(
    unit_of_work: UnitOfWorkInterface = Depends(get_public_runtime_write_unit_of_work),
) -> CancelExportJobUseCase:
    return CancelExportJobUseCase(unit_of_work)


def get_export_job_delete_usecase(
    unit_of_work: UnitOfWorkInterface = Depends(get_public_runtime_write_unit_of_work),
    storage: MediaStorageInterface = Depends(get_storage_service),
) -> DeleteExportJobUseCase:
    return DeleteExportJobUseCase(unit_of_work, storage)


def get_export_job_download_usecase(
    unit_of_work: UnitOfWorkInterface = Depends(get_unit_of_work),
) -> GetExportJobUseCase:
    return GetExportJobUseCase(unit_of_work)


def get_export_job_state_usecase(
    uow_factory: Callable[[], UnitOfWorkInterface] = Depends(get_background_runtime_write_unit_of_work_factory),
) -> ExportJobStateUseCase:
    return ExportJobStateUseCase(uow_factory)


def get_export_job_runner(
    request: Request,
    settings: Settings = Depends(get_settings),
    storage: MediaStorageInterface = Depends(get_storage_service),
    uow_factory: Callable[[], UnitOfWorkInterface] = Depends(get_background_runtime_write_unit_of_work_factory),
) -> ExportJobRunner:
    runner = getattr(request.app.state, "export_job_runner", None)
    if runner is None:
        runner = ExportJobRunner(
            uow_factory=uow_factory,
            storage=storage,
            settings=settings,
            heartbeat_interval_seconds=settings.maintenance.export_job_heartbeat_interval_seconds,
            shutdown_grace_seconds=settings.maintenance.shutdown_grace_seconds,
        )
        request.app.state.export_job_runner = runner
    return runner


def get_export_temporary_chat_usecase(
    storage: MediaStorageInterface = Depends(get_storage_service),
    uow: UnitOfWorkInterface = Depends(get_unit_of_work),
) -> ExportTemporaryChatUseCase:
    """Dependency provider for ExportTemporaryChatUseCase.

    Read-only path: uses get_unit_of_work (not the runtime write UoW), matching
    this use case never committing an insert/update.
    """
    return ExportTemporaryChatUseCase(storage, uow)


def get_import_chat_with_media_usecase(
    request: Request,
    storage: MediaStorageInterface = Depends(get_storage_service),
    uow: UnitOfWorkInterface = Depends(get_public_runtime_write_unit_of_work),
    image_transformer: ImageTransformerInterface = Depends(get_image_transformer),
    settings: Settings = Depends(get_settings),
) -> ImportChatWithMediaUseCase:
    """Dependency provider for ImportChatWithMediaUseCase."""
    media_settings: MediaSettings = settings.media
    archive_limits = ArchiveLimits(
        max_archive_bytes=settings.export.zip_import_max_archive_bytes,
        max_uncompressed_bytes=settings.export.zip_import_max_uncompressed_bytes,
        max_members=settings.export.zip_import_max_members,
    )
    return ImportChatWithMediaUseCase(
        storage,
        uow,
        image_transformer,
        media_settings,
        archive_limits,
        audio_sanitizer=request.app.state.audio_sanitizer,
    )


def get_import_temporary_chat_with_media_usecase(
    request: Request,
    storage: MediaStorageInterface = Depends(get_storage_service),
    uow: UnitOfWorkInterface = Depends(get_public_runtime_write_unit_of_work),
    image_transformer: ImageTransformerInterface = Depends(get_image_transformer),
    settings: Settings = Depends(get_settings),
) -> ImportTemporaryChatWithMediaUseCase:
    """Dependency provider for temporary ZIP import."""
    archive_limits = ArchiveLimits(
        max_archive_bytes=settings.export.zip_import_max_archive_bytes,
        max_uncompressed_bytes=settings.export.zip_import_max_uncompressed_bytes,
        max_members=settings.export.zip_import_max_members,
    )
    return ImportTemporaryChatWithMediaUseCase(
        storage,
        uow,
        image_transformer,
        settings.media,
        archive_limits,
        audio_sanitizer=request.app.state.audio_sanitizer,
    )
