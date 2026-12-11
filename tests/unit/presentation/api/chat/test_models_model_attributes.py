"""Acceptance tests for /models model attribute request contracts."""

from __future__ import annotations

import uuid
from unittest.mock import AsyncMock

import pytest

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.model_availability import ModelAvailability
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.presentation.api.chat_models import list_models
from filomesa.usecase.chat import ListModelsUseCase, ListModelsUseCaseResponse


@pytest.fixture
def mock_list_models_usecase() -> AsyncMock:
    return AsyncMock(spec=ListModelsUseCase)


def _user(user_id: uuid.UUID | None) -> User:
    return User(
        id=user_id,
        username="testuser",
        email="test@example.com",
        role=UserRole.USER,
        is_active=True,
    )


@pytest.mark.asyncio
async def test_list_models_passes_current_user_id_to_usecase(mock_list_models_usecase: AsyncMock) -> None:
    current_user = _user(uuid.uuid4())
    mock_list_models_usecase.execute.return_value = ListModelsUseCaseResponse(
        models=[], availability=ModelAvailability.NO_ACTIVE_PROVIDER
    )

    await list_models(current_user, mock_list_models_usecase)

    usecase_request = mock_list_models_usecase.execute.await_args[0][0]
    assert usecase_request.user_id == current_user.id


@pytest.mark.asyncio
async def test_list_models_missing_current_user_id_raises_auth_error(mock_list_models_usecase: AsyncMock) -> None:
    mock_list_models_usecase.execute.return_value = ListModelsUseCaseResponse(
        models=[], availability=ModelAvailability.NO_ACTIVE_PROVIDER
    )

    with pytest.raises(AppException) as exc_info:
        await list_models(_user(None), mock_list_models_usecase)

    assert exc_info.value.error_code == AuthErrorCode.USER_ID_MISSING
