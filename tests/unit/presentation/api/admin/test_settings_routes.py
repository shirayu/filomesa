"""Tests for admin settings route handlers."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pydantic import SecretStr
from starlette.datastructures import State
from starlette.requests import Request

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.media_cleanup_policy import (
    MediaCleanupMode,
    SystemMediaCleanupPolicy,
)
from filomesa.domain.value_objects.model_selector_settings import (
    ModelSelectorSettings,
)
from filomesa.domain.value_objects.system_config import (
    ApiKeyUpdateMode,
    AuthSettings,
    ExportLimitSettings,
    LiteLLMCatalogSettings,
    MediaSettings,
    SecurityHeaderSettings,
    SystemConfig,
)
from filomesa.domain.value_objects.system_config import (
    CorsSettings as DomainCorsSettings,
)
from filomesa.domain.value_objects.system_config import (
    LLMProviderSettings as DomainLLMProviderSettings,
)
from filomesa.domain.value_objects.system_config import (
    LoggingSettings as DomainLoggingSettings,
)
from filomesa.infrastructure.config.settings import Settings
from filomesa.infrastructure.server.media_runtime import close_media_runtime_transformers
from filomesa.presentation.api.admin.settings import _router as admin_settings
from filomesa.presentation.schemas.requests.admin import (
    ApiKeyUpdate,
    UpdateLlmProviderSettingsRequest,
)
from filomesa.presentation.schemas.requests.system_config import UpdateSystemConfigInternalRequest
from filomesa.presentation.schemas.responses.admin import SettingApplyState
from filomesa.usecase.system_config import (
    GetLlmCatalogStatusUseCase,
    GetLlmCatalogStatusUseCaseRequest,
    GetLlmCatalogStatusUseCaseResponse,
    GetSystemConfigUseCase,
    GetSystemConfigUseCaseRequest,
    GetSystemConfigUseCaseResponse,
    RefreshLlmCatalogUseCase,
    RefreshLlmCatalogUseCaseRequest,
    RefreshLlmCatalogUseCaseResponse,
    UpdateLlmCatalogSettingsUseCase,
    UpdateLlmCatalogSettingsUseCaseRequest,
    UpdateLlmCatalogSettingsUseCaseResponse,
    UpdateLlmProviderSettingsUseCase,
    UpdateLlmProviderSettingsUseCaseRequest,
    UpdateLlmProviderSettingsUseCaseResponse,
    UpdateMediaCleanupPolicyUseCase,
    UpdateMediaCleanupPolicyUseCaseRequest,
    UpdateMediaCleanupPolicyUseCaseResponse,
    UpdateMediaSettingsUseCase,
    UpdateMediaSettingsUseCaseRequest,
    UpdateMediaSettingsUseCaseResponse,
    UpdateModelSelectorSettingsUseCase,
    UpdateModelSelectorSettingsUseCaseRequest,
    UpdateModelSelectorSettingsUseCaseResponse,
    UpdateSystemConfigUseCase,
    UpdateSystemConfigUseCaseRequest,
    UpdateSystemConfigUseCaseResponse,
)
from tests.settings_factory import make_test_settings


class _CloseTrackingTransformer:
    def __init__(self) -> None:
        self.closed = False

    def close(self) -> None:
        self.closed = True


def _create_sample_settings() -> Settings:
    return make_test_settings(host="config-host", port=8100)


def _create_sample_config() -> SystemConfig:
    return SystemConfig(
        cors=DomainCorsSettings(
            origins=["https://frontend.example.com"],
            credentials=False,
            methods=["GET", "POST", "OPTIONS"],
            headers=["Authorization", "Content-Type"],
        ),
        security_headers=SecurityHeaderSettings(
            x_content_type_options="nosniff-custom",
            referrer_policy="no-referrer",
            content_security_policy="default-src 'none'",
        ),
        llm_provider=DomainLLMProviderSettings(
            provider_type="openai_compatible",
            base_url="http://swap.service.test/v1",
            api_key=None,
            timeout_seconds=55,
            model_management_url="http://swap.service.test",
        ),
        logging=DomainLoggingSettings(level="warning", format="%(levelname)s %(message)s"),
        auth=AuthSettings(access_session_expire_seconds=1200),
        model_selector=ModelSelectorSettings(),
    )


def _create_request(
    settings: Settings,
    image_transformer: object | None = None,
    state: State | None = None,
    path: str = "/api/admin/settings",
) -> Request:
    if state is None:
        state = State()
    state.settings = settings
    if image_transformer is not None:
        state.image_transformer = image_transformer
    app = SimpleNamespace(state=state)
    return Request({"type": "http", "method": "PUT", "path": path, "headers": [], "app": app})


@pytest.mark.asyncio
async def test_get_system_settings_returns_usecase_result() -> None:
    config = _create_sample_config()
    settings = _create_sample_settings()
    usecase = AsyncMock(spec=GetSystemConfigUseCase)
    usecase.execute.return_value = GetSystemConfigUseCaseResponse(config=config)

    result = await admin_settings.get_system_settings(settings=settings, usecase=usecase)

    usecase.execute.assert_called_once()
    request_arg = usecase.execute.call_args.args[0]
    assert isinstance(request_arg, GetSystemConfigUseCaseRequest)
    assert result.database.database == "filomesa"


@pytest.mark.asyncio
async def test_update_llm_provider_settings_maps_api_key_modes() -> None:
    settings = _create_sample_settings()
    body = UpdateLlmProviderSettingsRequest(
        provider_type="openai_compatible",
        base_url="http://llm:8000/v1",
        api_key=ApiKeyUpdate(mode=ApiKeyUpdateMode.SET, value=SecretStr("new-key")),
        timeout_seconds=60,
        model_management_url="http://llm:8000",
    )
    request = _create_request(settings, path="/api/admin/settings/llm/provider")
    config = _create_sample_config().model_copy(
        update={
            "llm_provider": DomainLLMProviderSettings(
                provider_type="openai_compatible",
                base_url="http://llm:8000/v1",
                api_key=SecretStr("new-key"),
                timeout_seconds=60,
                model_management_url="http://llm:8000",
            )
        }
    )
    usecase = AsyncMock(spec=UpdateLlmProviderSettingsUseCase)
    usecase.execute.return_value = UpdateLlmProviderSettingsUseCaseResponse(config=config)

    result = await admin_settings.update_llm_provider_settings(
        request=request, body=body, settings=settings, usecase=usecase
    )

    usecase.execute.assert_called_once()
    request_arg = usecase.execute.call_args.args[0]
    assert isinstance(request_arg, UpdateLlmProviderSettingsUseCaseRequest)
    assert request_arg.api_key.mode == ApiKeyUpdateMode.SET
    assert request_arg.api_key.value == "new-key"
    assert result.llm_provider.api_key == "***"


@pytest.mark.asyncio
async def test_update_media_settings_skips_media_runtime_apply_when_media_is_unchanged() -> None:
    settings = _create_sample_settings()
    body = settings.media
    old_transformer = _CloseTrackingTransformer()
    request = _create_request(settings, old_transformer, path="/api/admin/settings/media")
    config = _create_sample_config().model_copy(update={"media": settings.media})
    usecase = AsyncMock(spec=UpdateMediaSettingsUseCase)
    usecase.execute.return_value = UpdateMediaSettingsUseCaseResponse(config=config)

    with patch("filomesa.presentation.api.admin.settings._router.apply_media_runtime_settings") as apply_media:
        result = await admin_settings.update_media_settings(request=request, body=body, usecase=usecase)

    apply_media.assert_not_called()
    assert result.media.small_image_quality_apply_state == SettingApplyState.APPLIED
    assert request.app.state.settings is settings
    assert request.app.state.image_transformer is old_transformer


@pytest.mark.asyncio
async def test_update_media_settings_wraps_media_runtime_apply_failure() -> None:
    settings = _create_sample_settings()
    body = MediaSettings(small_image_quality=99)
    request = _create_request(settings, _CloseTrackingTransformer(), path="/api/admin/settings/media")
    config = _create_sample_config().model_copy(update={"media": body})
    usecase = AsyncMock(spec=UpdateMediaSettingsUseCase)
    usecase.execute.return_value = UpdateMediaSettingsUseCaseResponse(config=config)

    with (
        patch(
            "filomesa.presentation.api.admin.settings._router.apply_media_runtime_settings",
            side_effect=RuntimeError("runtime apply failed"),
        ),
        pytest.raises(AppException) as exc_info,
    ):
        await admin_settings.update_media_settings(request=request, body=body, usecase=usecase)

    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR
    assert exc_info.value.message is not None
    assert "media runtime settings could not be applied" in exc_info.value.message


@pytest.mark.asyncio
async def test_update_media_settings_serializes_concurrent_runtime_apply() -> None:
    settings = _create_sample_settings()
    state = State()
    old_transformer = _CloseTrackingTransformer()
    request_a = _create_request(settings, old_transformer, state=state, path="/api/admin/settings/media")
    request_b = _create_request(settings, state=state, path="/api/admin/settings/media")
    body_a = MediaSettings(small_image_quality=90)
    body_b = MediaSettings(small_image_quality=80)
    first_entered = asyncio.Event()
    release_first = asyncio.Event()
    second_entered = asyncio.Event()
    entered_qualities: list[int] = []

    async def execute(request: UpdateMediaSettingsUseCaseRequest) -> UpdateMediaSettingsUseCaseResponse:
        media = request.media
        entered_qualities.append(media.small_image_quality)
        if media.small_image_quality == 90:
            first_entered.set()
            await release_first.wait()
        else:
            second_entered.set()
        return UpdateMediaSettingsUseCaseResponse(config=_create_sample_config().model_copy(update={"media": media}))

    usecase = AsyncMock(spec=UpdateMediaSettingsUseCase)
    usecase.execute.side_effect = execute

    task_a = asyncio.create_task(admin_settings.update_media_settings(request=request_a, body=body_a, usecase=usecase))
    await asyncio.wait_for(first_entered.wait(), timeout=1)
    task_b = asyncio.create_task(admin_settings.update_media_settings(request=request_b, body=body_b, usecase=usecase))
    await asyncio.sleep(0)

    assert second_entered.is_set() is False

    release_first.set()
    result_a, result_b = await asyncio.wait_for(asyncio.gather(task_a, task_b), timeout=2)

    try:
        assert entered_qualities == [90, 80]
        assert result_a.media.active_small_image_quality == 90
        assert result_b.media.active_small_image_quality == 80
        assert state.settings.media.small_image_quality == 80
        assert state.retired_image_transformers[0] is old_transformer
        assert old_transformer.closed is False
    finally:
        close_media_runtime_transformers(state)


@pytest.mark.asyncio
async def test_update_model_selector_settings_passes_region_payload() -> None:
    settings = _create_sample_settings()
    body = ModelSelectorSettings(context_window_overrides=[])
    request = _create_request(settings, path="/api/admin/settings/model/selector")
    config = _create_sample_config().model_copy(update={"model_selector": body})
    usecase = AsyncMock(spec=UpdateModelSelectorSettingsUseCase)
    usecase.execute.return_value = UpdateModelSelectorSettingsUseCaseResponse(config=config)

    result = await admin_settings.update_model_selector_settings(
        request=request, body=body, settings=settings, usecase=usecase
    )

    usecase.execute.assert_called_once()
    request_arg = usecase.execute.call_args.args[0]
    assert isinstance(request_arg, UpdateModelSelectorSettingsUseCaseRequest)
    assert request_arg.model_selector == body
    assert result.model_selector.context_window_overrides == []


@pytest.mark.asyncio
async def test_update_media_cleanup_policy_passes_region_payload() -> None:
    settings = _create_sample_settings()
    body = SystemMediaCleanupPolicy(mode=MediaCleanupMode.IMMEDIATE)
    request = _create_request(settings, path="/api/admin/settings/media/cleanup")
    config = _create_sample_config().model_copy(update={"media_cleanup_policy": body})
    usecase = AsyncMock(spec=UpdateMediaCleanupPolicyUseCase)
    usecase.execute.return_value = UpdateMediaCleanupPolicyUseCaseResponse(config=config)

    result = await admin_settings.update_media_cleanup_policy(request=request, body=body, usecase=usecase)

    usecase.execute.assert_called_once()
    request_arg = usecase.execute.call_args.args[0]
    assert isinstance(request_arg, UpdateMediaCleanupPolicyUseCaseRequest)
    assert request_arg.media_cleanup_policy == body
    assert result.media_cleanup_policy.mode == MediaCleanupMode.IMMEDIATE


@pytest.mark.asyncio
async def test_update_llm_catalog_settings_passes_region_payload_and_updates_catalog_client() -> None:
    settings = _create_sample_settings()
    body = LiteLLMCatalogSettings(fetch_url="https://example.test/updated-catalog.json", ttl_seconds=1800)
    request = _create_request(settings, path="/api/admin/settings/llm/catalog")
    config = _create_sample_config().model_copy(update={"llm_catalog": body})
    usecase = AsyncMock(spec=UpdateLlmCatalogSettingsUseCase)
    usecase.execute.return_value = UpdateLlmCatalogSettingsUseCaseResponse(config=config)
    catalog_client = MagicMock()

    result = await admin_settings.update_llm_catalog_settings(
        request=request, body=body, settings=settings, usecase=usecase, catalog_client=catalog_client
    )

    usecase.execute.assert_called_once()
    request_arg = usecase.execute.call_args.args[0]
    assert isinstance(request_arg, UpdateLlmCatalogSettingsUseCaseRequest)
    assert request_arg.llm_catalog == body
    assert result.llm_catalog.fetch_url == "https://example.test/updated-catalog.json"
    catalog_client.set_fetch_url.assert_called_once_with("https://example.test/updated-catalog.json")
    catalog_client.set_ttl_seconds.assert_called_once_with(1800)


@pytest.mark.asyncio
async def test_get_llm_catalog_status_returns_usecase_result() -> None:
    fetched_at = datetime.now(UTC)
    usecase = AsyncMock(spec=GetLlmCatalogStatusUseCase)
    usecase.execute.return_value = GetLlmCatalogStatusUseCaseResponse(
        fetched_at=fetched_at,
        fetch_url="https://example.test/catalog.json",
        model_count=7,
    )

    result = await admin_settings.get_llm_catalog_status(usecase=usecase)

    usecase.execute.assert_called_once_with(GetLlmCatalogStatusUseCaseRequest())
    assert result.fetched_at == fetched_at
    assert result.fetch_url == "https://example.test/catalog.json"
    assert result.model_count == 7


@pytest.mark.asyncio
async def test_refresh_llm_catalog_returns_refresh_result() -> None:
    usecase = AsyncMock(spec=RefreshLlmCatalogUseCase)
    usecase.execute.return_value = RefreshLlmCatalogUseCaseResponse(refreshed=True, model_count=42)

    result = await admin_settings.refresh_llm_catalog(usecase=usecase)

    usecase.execute.assert_called_once_with(RefreshLlmCatalogUseCaseRequest())
    assert result.refreshed is True
    assert result.model_count == 42


@pytest.mark.asyncio
async def test_update_system_config_internal_returns_response_when_media_is_unchanged() -> None:
    settings = _create_sample_settings()
    request = _create_request(settings, path="/api/admin/settings/internal/full")
    config = _create_sample_config().model_copy(update={"media": settings.media})
    body = UpdateSystemConfigInternalRequest.model_validate(config.model_dump())
    usecase = AsyncMock(spec=UpdateSystemConfigUseCase)
    usecase.execute.return_value = UpdateSystemConfigUseCaseResponse(config=config)

    with (
        patch("filomesa.presentation.api.admin.settings._internal.setup_logging") as setup_logging_mock,
        patch("filomesa.presentation.api.admin.settings._internal.apply_media_runtime_settings") as apply_media,
    ):
        result = await admin_settings.update_system_config_internal(
            request=request, body=body, usecase=usecase, catalog_client=MagicMock()
        )

    usecase.execute.assert_called_once()
    request_arg = usecase.execute.call_args.args[0]
    assert isinstance(request_arg, UpdateSystemConfigUseCaseRequest)
    assert request_arg.payload.media == settings.media
    setup_logging_mock.assert_called_once()
    apply_media.assert_not_called()
    assert result.media.small_image_quality_apply_state == SettingApplyState.APPLIED


@pytest.mark.asyncio
async def test_update_system_config_internal_wraps_media_runtime_apply_failure() -> None:
    settings = _create_sample_settings()
    body = UpdateSystemConfigInternalRequest(media=MediaSettings(small_image_quality=99), export=ExportLimitSettings())
    request = _create_request(settings, _CloseTrackingTransformer(), path="/api/admin/settings/internal/full")
    config = _create_sample_config().model_copy(update={"media": body.media})
    usecase = AsyncMock(spec=UpdateSystemConfigUseCase)
    usecase.execute.return_value = UpdateSystemConfigUseCaseResponse(config=config)

    with (
        patch("filomesa.presentation.api.admin.settings._internal.setup_logging"),
        patch(
            "filomesa.presentation.api.admin.settings._internal.apply_media_runtime_settings",
            side_effect=RuntimeError("runtime apply failed"),
        ),
        pytest.raises(AppException) as exc_info,
    ):
        await admin_settings.update_system_config_internal(
            request=request, body=body, usecase=usecase, catalog_client=MagicMock()
        )

    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR
    assert exc_info.value.message is not None
    assert "media runtime settings could not be applied" in exc_info.value.message
