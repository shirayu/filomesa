"""Tests for export/import dependency providers."""

from unittest.mock import MagicMock

from fastapi import FastAPI
from starlette.requests import Request

from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.image_transformer import ImageTransformerInterface
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.value_objects.system_config import ExportLimitSettings, MediaSettings
from filomesa.infrastructure.config.models import Settings
from filomesa.presentation.dependencies.export_dependencies import (
    get_export_chat_with_media_usecase,
    get_export_job_cancel_usecase,
    get_export_job_create_usecase,
    get_export_job_delete_usecase,
    get_export_job_download_usecase,
    get_export_job_list_usecase,
    get_export_job_runner,
    get_export_job_runtime_uow,
    get_export_job_state_usecase,
    get_export_job_status_usecase,
    get_import_chat_with_media_usecase,
    get_import_temporary_chat_with_media_usecase,
)
from tests.fakes.media_storage import FakeMediaStorage
from tests.settings_factory import make_test_settings
from tests.unit.stubs.unit_of_work import StubUnitOfWork


def test_export_and_import_dependencies_build_use_cases_from_runtime_values() -> None:
    storage = MagicMock(spec=MediaStorageInterface)
    uow = MagicMock(spec=UnitOfWorkInterface)
    image_transformer = MagicMock(spec=ImageTransformerInterface)
    settings = MagicMock(spec=Settings)
    settings.media = MediaSettings()
    settings.export = ExportLimitSettings(
        zip_max_sessions=30,
        zip_max_media_total_bytes=10,
        zip_import_max_archive_bytes=10,
        zip_import_max_uncompressed_bytes=20,
        zip_import_max_members=3,
    )
    app = FastAPI()
    app.state.audio_sanitizer = object()
    request = Request({"type": "http", "app": app})

    assert get_export_chat_with_media_usecase(storage, uow).__class__.__name__ == "ExportChatWithMediaUseCase"
    use_case = get_import_chat_with_media_usecase(request, storage, uow, image_transformer, settings)
    assert use_case.__class__.__name__ == "ImportChatWithMediaUseCase"
    assert use_case._media_persister._audio_sanitizer is app.state.audio_sanitizer
    temporary_use_case = get_import_temporary_chat_with_media_usecase(
        request, storage, uow, image_transformer, settings
    )
    assert temporary_use_case.__class__.__name__ == "ImportTemporaryChatWithMediaUseCase"
    assert temporary_use_case._media_persister._audio_sanitizer is app.state.audio_sanitizer


def test_export_job_usecase_dependencies_preserve_their_transaction_owners() -> None:
    runtime_uow = MagicMock(spec=UnitOfWorkInterface)
    query_uow = MagicMock(spec=UnitOfWorkInterface)
    runtime_factory = StubUnitOfWork
    storage = FakeMediaStorage()

    assert get_export_job_runtime_uow(runtime_uow) is runtime_uow
    assert get_export_job_create_usecase(runtime_uow)._uow is runtime_uow
    assert get_export_job_status_usecase(runtime_uow)._uow is runtime_uow
    assert get_export_job_list_usecase(query_uow)._uow is query_uow
    assert get_export_job_cancel_usecase(runtime_uow)._uow is runtime_uow
    assert get_export_job_delete_usecase(runtime_uow, storage)._storage is storage
    assert get_export_job_download_usecase(query_uow)._uow is query_uow
    assert get_export_job_state_usecase(runtime_factory)._uow_factory is runtime_factory


def test_export_job_runner_dependency_reuses_app_instance_or_creates_it() -> None:
    app = FastAPI()
    request = Request({"type": "http", "app": app})
    settings = make_test_settings()
    storage = FakeMediaStorage()
    existing = object()
    app.state.export_job_runner = existing

    assert get_export_job_runner(request, settings, storage, StubUnitOfWork) is existing

    del app.state.export_job_runner
    runner = get_export_job_runner(request, settings, storage, StubUnitOfWork)
    assert runner is app.state.export_job_runner
    assert runner._settings is settings
    assert runner._storage is storage
    assert runner._heartbeat_interval_seconds == settings.maintenance.export_job_heartbeat_interval_seconds
    assert runner.shutdown_grace_seconds == settings.maintenance.shutdown_grace_seconds
