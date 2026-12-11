"""Tests for user setting use case dependency providers."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.presentation.dependencies import (
    user_setting_usecase_dependencies as setting_deps,
)
from tests.factories import make_typed_double


@pytest.mark.asyncio
async def test_user_setting_usecase_dependencies(monkeypatch: pytest.MonkeyPatch) -> None:
    """User setting dependency providers should construct use cases with UoW."""
    get_uc = MagicMock(return_value=object())
    update_uc = MagicMock(return_value=object())
    monkeypatch.setattr(setting_deps, "GetUserSettingUseCase", get_uc)
    monkeypatch.setattr(setting_deps, "UpdateUserSettingUseCase", update_uc)

    uow = make_typed_double(UnitOfWorkInterface)
    settings = MagicMock()
    settings.media = MediaSettings()
    settings.maintenance_execution.cleanup_expired_pending_media.pending_retention_seconds = 7200
    provider_registry = MagicMock()

    result_get = await setting_deps.get_get_user_setting_usecase(uow, settings)
    result_update = await setting_deps.get_update_user_setting_usecase(uow, settings, provider_registry)

    get_uc.assert_called_once_with(uow, settings.media, 7200)
    update_uc.assert_called_once_with(uow, settings.media, 7200, provider_registry)
    assert result_get is get_uc.return_value
    assert result_update is update_uc.return_value
