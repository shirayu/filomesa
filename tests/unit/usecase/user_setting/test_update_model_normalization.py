"""Tests for provider qualification during user setting updates."""

import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from filomesa.domain.services.provider_registry import ProviderRegistryInterface
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.usecase.user_setting_update import UpdateUserSettingUseCase, UpdateUserSettingUseCaseRequest
from tests.unit.stubs.unit_of_work import StubUnitOfWork


@pytest.mark.asyncio
async def test_update_user_setting_qualifies_default_model_with_registry() -> None:
    uow = StubUnitOfWork()
    registry = MagicMock(spec=ProviderRegistryInterface)
    registry.resolve_identifier_async = AsyncMock(
        spec=ProviderRegistryInterface.resolve_identifier_async,
        return_value=ModelIdentifier.parse("provider-a/model-a"),
    )
    use_case = UpdateUserSettingUseCase(
        unit_of_work=uow,
        media_settings=MediaSettings(),
        pending_retention_seconds=24 * 3600,
        provider_registry=registry,
    )

    result = await use_case.execute(UpdateUserSettingUseCaseRequest(user_id=uuid.uuid4(), default_model="model-a"))

    assert result.setting.model_runtime.default_model == "provider-a/model-a"
    await_args = registry.resolve_identifier_async.await_args
    assert await_args is not None
    assert await_args.args[0].to_wire_value() == "model-a"
