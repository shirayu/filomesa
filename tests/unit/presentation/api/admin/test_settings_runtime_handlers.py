"""Tests for admin settings runtime-application error boundaries."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from starlette.datastructures import State
from starlette.requests import Request

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.system_config import ExportLimitSettings, SystemConfig
from filomesa.presentation.api.admin.settings import _chat_streaming, _internal, _maintenance, _router_export
from filomesa.presentation.schemas.requests.admin import (
    UpdateChatStreamingSettingsRequest,
    UpdateExportLimitSettingsRequest,
    UpdateMaintenanceSettingsRequest,
)
from filomesa.presentation.schemas.requests.system_config import UpdateSystemConfigInternalRequest
from filomesa.usecase.system_config import (
    UpdateChatStreamingSettingsUseCase,
    UpdateChatStreamingSettingsUseCaseResponse,
    UpdateExportLimitSettingsUseCase,
    UpdateExportLimitSettingsUseCaseResponse,
    UpdateMaintenanceSettingsUseCase,
    UpdateMaintenanceSettingsUseCaseResponse,
    UpdateSystemConfigUseCase,
    UpdateSystemConfigUseCaseResponse,
)
from tests.settings_factory import make_test_settings


def _request() -> Request:
    state = State()
    state.settings = make_test_settings()
    return Request(
        {
            "type": "http",
            "method": "PUT",
            "path": "/api/admin/settings",
            "headers": [],
            "app": SimpleNamespace(state=state),
        }
    )


@pytest.mark.asyncio
async def test_chat_streaming_handler_maps_runtime_failure() -> None:
    request = _request()
    body = UpdateChatStreamingSettingsRequest(abort_persist_timeout_seconds=17)
    usecase = AsyncMock(spec=UpdateChatStreamingSettingsUseCase)
    usecase.execute.return_value = UpdateChatStreamingSettingsUseCaseResponse(config=SystemConfig(chat_streaming=body))

    with (
        patch(
            "filomesa.presentation.api.admin.settings._chat_streaming.apply_chat_streaming_runtime_settings",
            side_effect=RuntimeError("runtime apply failed"),
        ),
        pytest.raises(AppException) as exc_info,
    ):
        await _chat_streaming.handle_update_chat_streaming_settings(request, body, usecase)

    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR
    assert "chat streaming runtime settings could not be applied" in (exc_info.value.message or "")


@pytest.mark.asyncio
async def test_maintenance_handler_maps_runtime_failure() -> None:
    request = _request()
    body = UpdateMaintenanceSettingsRequest()
    usecase = AsyncMock(spec=UpdateMaintenanceSettingsUseCase)
    usecase.execute.return_value = UpdateMaintenanceSettingsUseCaseResponse(config=SystemConfig(maintenance=body))

    with (
        patch(
            "filomesa.presentation.api.admin.settings._maintenance.apply_maintenance_runtime_settings",
            side_effect=RuntimeError("runtime apply failed"),
        ),
        pytest.raises(AppException) as exc_info,
    ):
        await _maintenance.handle_update_maintenance_settings(request, body, usecase)

    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR
    assert "maintenance runtime settings could not be applied" in (exc_info.value.message or "")


@pytest.mark.asyncio
async def test_export_route_maps_runtime_failure() -> None:
    request = _request()
    body = UpdateExportLimitSettingsRequest(
        zip_max_sessions=77,
        zip_max_media_total_bytes=524288000,
        zip_import_max_archive_bytes=104857600,
        zip_import_max_uncompressed_bytes=524288000,
        zip_import_max_members=1000,
        export_job_retention_seconds=86400,
        export_job_max_archive_bytes=2147483648,
    )
    usecase = AsyncMock(spec=UpdateExportLimitSettingsUseCase)
    usecase.execute.return_value = UpdateExportLimitSettingsUseCaseResponse(
        config=SystemConfig(export=ExportLimitSettings.model_validate(body.model_dump()))
    )

    with (
        patch(
            "filomesa.presentation.api.admin.settings._router_export.apply_export_runtime_settings",
            side_effect=RuntimeError("runtime apply failed"),
        ),
        pytest.raises(AppException) as exc_info,
    ):
        await _router_export.update_export_limit_settings(request, body, usecase)

    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR
    assert "export runtime settings could not be applied" in (exc_info.value.message or "")


@pytest.mark.asyncio
async def test_export_route_skips_runtime_apply_when_limits_are_unchanged() -> None:
    request = _request()
    body = UpdateExportLimitSettingsRequest(
        zip_max_sessions=30,
        zip_max_media_total_bytes=524288000,
        zip_import_max_archive_bytes=104857600,
        zip_import_max_uncompressed_bytes=524288000,
        zip_import_max_members=1000,
        export_job_retention_seconds=86400,
        export_job_max_archive_bytes=2147483648,
    )
    usecase = AsyncMock(spec=UpdateExportLimitSettingsUseCase)
    usecase.execute.return_value = UpdateExportLimitSettingsUseCaseResponse(
        config=SystemConfig(export=request.app.state.settings.export)
    )

    with patch("filomesa.presentation.api.admin.settings._router_export.apply_export_runtime_settings") as apply_export:
        result = await _router_export.update_export_limit_settings(request, body, usecase)

    apply_export.assert_not_called()
    assert result.export.zip_max_sessions == request.app.state.settings.export.zip_max_sessions


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("runtime_name", "error_text"),
    [
        ("apply_export_runtime_settings", "export runtime settings could not be applied"),
        ("apply_maintenance_runtime_settings", "maintenance runtime settings could not be applied"),
        ("apply_chat_streaming_runtime_settings", "chat streaming runtime settings could not be applied"),
    ],
)
async def test_internal_handler_maps_runtime_failures(runtime_name: str, error_text: str) -> None:
    request = _request()
    settings = request.app.state.settings
    export = settings.export
    if runtime_name == "apply_export_runtime_settings":
        export = export.model_copy(update={"zip_max_sessions": export.zip_max_sessions + 1})
    config = SystemConfig(
        media=settings.media,
        export=export,
    )
    usecase = AsyncMock(spec=UpdateSystemConfigUseCase)
    usecase.execute.return_value = UpdateSystemConfigUseCaseResponse(config=config)
    body = UpdateSystemConfigInternalRequest(export=ExportLimitSettings())

    with (
        patch("filomesa.presentation.api.admin.settings._internal.setup_logging"),
        patch(f"filomesa.presentation.api.admin.settings._internal.{runtime_name}", side_effect=RuntimeError("failed")),
        pytest.raises(AppException) as exc_info,
    ):
        await _internal.handle_update_system_config_internal(request, body, usecase, MagicMock())

    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR
    assert error_text in (exc_info.value.message or "")
