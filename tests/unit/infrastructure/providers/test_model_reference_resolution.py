"""Runtime acceptance tests for provider/model reference resolution and unselected defaults."""

from importlib import import_module
from typing import Any, Protocol, runtime_checkable
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID

import pytest
from pydantic import BaseModel

from filomesa.domain.entities.provider_config import ProviderConfig
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.llm_provider import LLMProviderInterface
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.provider_model import ProviderModel as Model
from filomesa.domain.value_objects.system_config import ClientImageResizePolicy, MediaSettings
from filomesa.infrastructure.database.config_models import ProviderConfig as ProviderConfigModel
from filomesa.presentation.cli.chat import _resolve_cli_model
from filomesa.presentation.cli.settings import CLISettings
from filomesa.presentation.schemas.requests.provider import CreateProviderRequest, UpdateProviderRequest
from filomesa.presentation.schemas.responses.provider import ProviderResponse
from filomesa.usecase.provider.create import CreateProviderUseCaseRequest
from filomesa.usecase.provider.delete import DeleteProviderUseCase, DeleteProviderUseCaseRequest
from filomesa.usecase.provider.update import UpdateProviderUseCaseRequest
from filomesa.usecase.user_setting_update import (
    UpdateUserSettingUseCase,
    UpdateUserSettingUseCaseRequest,
)
from tests.factories.provider_registry import make_provider_registry
from tests.unit.stubs.unit_of_work import StubUnitOfWork


@runtime_checkable
class _RouteWithPath(Protocol):
    path: str


def _provider() -> MagicMock:
    """Build a provider double whose identity is observable by registry tests."""
    provider = MagicMock(spec=LLMProviderInterface)
    provider.get_available_models = AsyncMock(return_value=[])
    return provider


def _catalog_provider(model_ids: list[str]) -> MagicMock:
    provider = _provider()
    provider.get_available_models = AsyncMock(
        return_value=[Model(id=model_id, created=0, object="model", owned_by="test") for model_id in model_ids]
    )
    return provider


def _provider_rows(active_count: int) -> list[MagicMock]:
    rows: list[MagicMock] = []
    for index in range(active_count):
        rows.append(MagicMock(id=f"provider-{index}", is_active=True))
    if active_count == 0:
        rows.append(MagicMock(id="inactive", is_active=False))
    return rows


def _diagnostic_probe(monkeypatch: pytest.MonkeyPatch, rows: list[MagicMock]) -> Any:
    module = import_module("filomesa.infrastructure.server.startup_diagnostics")
    probes = module.ReadOnlyStartupProbes.__new__(module.ReadOnlyStartupProbes)
    probes._db_manager = MagicMock()
    result = MagicMock()
    result.scalars.return_value.all.return_value = rows
    session = AsyncMock()
    session.__aenter__.return_value = session
    session.execute.return_value = result
    monkeypatch.setattr(module, "AsyncSession", MagicMock(return_value=session))
    monkeypatch.setattr(module, "validate_provider_config", MagicMock())
    return probes


@pytest.mark.asyncio
async def test_one_active_provider_resolves_unqualified_model_without_default() -> None:
    registry = make_provider_registry()
    provider = _catalog_provider(["gpt-4o"])
    registry.register("primary", provider, is_active=True)

    resolved = await registry.resolve_async(ModelIdentifier.parse("gpt-4o"))

    assert resolved is provider


@pytest.mark.asyncio
async def test_zero_active_providers_reject_unqualified_model_with_contract_error() -> None:
    registry = make_provider_registry()
    before = registry.list_provider_ids()

    with pytest.raises(AppException) as exc_info:
        await registry.resolve_async(ModelIdentifier.parse("gpt-4o"))

    assert exc_info.value.error_code.value == "error.provider.noActiveProvider"
    assert registry.list_provider_ids() == before


@pytest.mark.asyncio
async def test_multiple_active_providers_reject_unqualified_model_without_mutation() -> None:
    registry = make_provider_registry()
    first = _provider()
    second = _catalog_provider(["gpt-4o"])
    registry.register("primary", first, is_active=True)
    registry.register("secondary", second, is_active=True)
    before = registry.list_provider_ids()

    with pytest.raises(AppException) as exc_info:
        await registry.resolve_async(ModelIdentifier.parse("gpt-4o"))

    assert exc_info.value.error_code.value == "error.provider.ambiguousModelReference"
    assert registry.list_provider_ids() == before
    assert registry.get("primary") is first
    assert registry.get("secondary") is second


@pytest.mark.asyncio
async def test_qualified_model_reference_resolves_the_named_provider() -> None:
    registry = make_provider_registry()
    first = _provider()
    second = _catalog_provider(["gpt-4o"])
    registry.register("primary", first, is_active=True)
    registry.register("secondary", second, is_active=True)

    assert await registry.resolve_async(ModelIdentifier.parse("secondary/gpt-4o")) is second


@pytest.mark.parametrize(
    ("model_reference", "error_wire_value"),
    (
        ("inactive/gpt-4o", "error.provider.inactive"),
        ("deleted/gpt-4o", "error.provider.notFound"),
    ),
)
@pytest.mark.asyncio
async def test_invalid_qualified_provider_reference_fails_closed(model_reference: str, error_wire_value: str) -> None:
    registry = make_provider_registry()
    registry.register("inactive", _provider(), is_active=False)
    before = registry.list_provider_ids()

    with pytest.raises(AppException) as exc_info:
        await registry.resolve_async(ModelIdentifier.parse(model_reference))

    assert exc_info.value.error_code.value == error_wire_value
    assert registry.list_provider_ids() == before


@pytest.mark.asyncio
async def test_unknown_model_is_rejected_instead_of_resolving_by_provider_only() -> None:
    registry = make_provider_registry()
    provider = _catalog_provider(["gpt-4o"])
    registry.register("primary", provider, is_active=True)
    before = registry.list_provider_ids()

    with pytest.raises(AppException) as exc_info:
        await registry.resolve_async(ModelIdentifier.parse("primary/missing-model"))

    assert exc_info.value.error_code.value == "error.provider.modelNotFound"
    assert registry.list_provider_ids() == before
    assert registry.get("primary") is provider


@pytest.mark.asyncio
async def test_default_model_round_trips_as_qualified_value_or_null_without_inference() -> None:
    unit_of_work = StubUnitOfWork()
    use_case = UpdateUserSettingUseCase(
        unit_of_work,
        media_settings=MediaSettings(client_image_resize_policy=ClientImageResizePolicy.USER_CONFIGURABLE),
        pending_retention_seconds=24 * 3600,
    )
    user_id = UUID("00000000-0000-0000-0000-000000000001")

    qualified = await use_case.execute(
        UpdateUserSettingUseCaseRequest(
            user_id=user_id,
            default_model="secondary/gpt-4o",
        )
    )
    assert qualified.setting.model_runtime.default_model == "secondary/gpt-4o"

    cleared = await use_case.execute(
        UpdateUserSettingUseCaseRequest(
            user_id=user_id,
            default_model=None,
        )
    )
    assert cleared.setting.model_runtime.default_model is None
    stored = await unit_of_work.user_setting_query.get_by_user_id(user_id)
    assert stored is not None
    assert stored.setting.model_runtime.default_model is None


@pytest.mark.asyncio
async def test_unqualified_default_model_is_normalized_to_the_unique_provider() -> None:
    use_case = UpdateUserSettingUseCase(
        StubUnitOfWork(),
        media_settings=MediaSettings(client_image_resize_policy=ClientImageResizePolicy.USER_CONFIGURABLE),
        pending_retention_seconds=24 * 3600,
    )

    result = await use_case.execute(
        UpdateUserSettingUseCaseRequest(
            user_id=UUID("00000000-0000-0000-0000-000000000001"),
            default_model="gpt-4o",
        )
    )

    assert result.setting.model_runtime.default_model == "primary/gpt-4o"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("active_count", "startup_error_wire_value"),
    (
        (0, "error.provider.noActiveProvider"),
        (1, None),
        (2, None),
    ),
)
async def test_startup_diagnosis_uses_active_provider_count_not_default_flag(
    monkeypatch: pytest.MonkeyPatch,
    active_count: int,
    startup_error_wire_value: str | None,
) -> None:
    report = await _diagnostic_probe(monkeypatch, _provider_rows(active_count)).check_provider_configuration()

    if startup_error_wire_value is None:
        assert report is None
    else:
        assert report is not None
        assert report.error_code.value == startup_error_wire_value


def test_provider_mutation_contract_has_no_default_field_or_default_route() -> None:
    fields: list[type[BaseModel]] = [
        CreateProviderRequest,
        UpdateProviderRequest,
        ProviderResponse,
        ProviderConfig,
        ProviderConfigModel,
        CreateProviderUseCaseRequest,
        UpdateProviderUseCaseRequest,
    ]
    assert all("is_default" not in model.model_fields for model in fields)

    from filomesa.presentation.api.providers import router

    route_paths = [route.path for route in router.routes if isinstance(route, _RouteWithPath)]
    assert not any(path.endswith("/default") for path in route_paths)


@pytest.mark.asyncio
async def test_provider_without_default_flag_can_be_deleted() -> None:
    unit_of_work = StubUnitOfWork()
    config = ProviderConfig(
        id="legacy-default",
        name="Legacy Default",
        provider_type="openai_compatible",
        base_url="https://provider.example/v1",
    )
    await unit_of_work.provider_config_command.create(config, None)
    registry = make_provider_registry()
    registry.register(config.id, _provider())

    result = await DeleteProviderUseCase(unit_of_work, registry).execute(
        DeleteProviderUseCaseRequest(provider_id=config.id)
    )

    assert result.success is True
    assert registry.list_provider_ids() == []


def test_cli_requires_explicit_model_when_default_model_is_null() -> None:
    with pytest.raises(AppException) as exc_info:
        _resolve_cli_model(None, CLISettings(default_model=None))

    assert exc_info.value.error_code.value == "error.provider.modelSelectionRequired"
