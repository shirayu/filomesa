"""Tests for model annotation copy endpoint."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI

from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import AuthErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.model_annotation_copy import (
    ModelAnnotationCopyRequest,
    ModelAnnotationCopyResult,
    ModelAnnotationCopySourceKind,
    ModelAnnotationCopyTargetResult,
)
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.domain.value_objects.user_setting import UserSetting
from filomesa.infrastructure.server.exceptions import add_exception_handlers
from filomesa.presentation.api.auth import get_current_user
from filomesa.presentation.api.chat_models import copy_model_annotation
from filomesa.presentation.api.chat_models import router as chat_models_router
from filomesa.presentation.dependencies.usecase_dependencies import get_copy_model_annotation_usecase
from filomesa.usecase.chat import CopyModelAnnotationUseCase, CopyModelAnnotationUseCaseResponse
from tests.factories import make_http_test_client, validate_json_object


@pytest.fixture
def mock_copy_usecase() -> AsyncMock:
    return AsyncMock(spec=CopyModelAnnotationUseCase)


def _request() -> ModelAnnotationCopyRequest:
    return ModelAnnotationCopyRequest(
        source_canonical_model_key="mk1:source:aaaaaaaaaaaa",
        target_canonical_model_keys=["mk1:target:bbbbbbbbbbbb"],
    )


def _result() -> ModelAnnotationCopyResult:
    return ModelAnnotationCopyResult(
        source_canonical_model_key="mk1:source:aaaaaaaaaaaa",
        source_kind=ModelAnnotationCopySourceKind.ACTIVE,
        copied_targets=[
            ModelAnnotationCopyTargetResult(
                target_canonical_model_key="mk1:target:bbbbbbbbbbbb",
                target_annotation_fields=[],
            )
        ],
    )


@pytest.mark.asyncio
async def test_copy_model_annotation_success(mock_copy_usecase: AsyncMock, sample_user: User) -> None:
    assert sample_user.id is not None
    result = _result()
    mock_copy_usecase.execute.return_value = CopyModelAnnotationUseCaseResponse(
        setting=UserSetting(user_id=sample_user.id),
        result=result,
    )

    response = await copy_model_annotation(_request(), sample_user, mock_copy_usecase)

    assert response == result
    usecase_request = mock_copy_usecase.execute.await_args[0][0]
    assert usecase_request.user_id == sample_user.id
    assert usecase_request.command.source_canonical_model_key == "mk1:source:aaaaaaaaaaaa"


@pytest.mark.asyncio
async def test_copy_model_annotation_rejects_user_without_id(mock_copy_usecase: AsyncMock) -> None:
    user = User(username="testuser", email="test@example.com", role=UserRole.USER, is_active=True)

    with pytest.raises(AppException) as exc_info:
        await copy_model_annotation(_request(), user, mock_copy_usecase)

    assert exc_info.value.error_code == AuthErrorCode.USER_ID_MISSING
    mock_copy_usecase.execute.assert_not_awaited()


def test_copy_model_annotation_api_format(mock_copy_usecase: AsyncMock, sample_user: User) -> None:
    assert sample_user.id is not None
    mock_copy_usecase.execute.return_value = CopyModelAnnotationUseCaseResponse(
        setting=UserSetting(user_id=sample_user.id),
        result=_result(),
    )

    app = FastAPI()
    app.include_router(chat_models_router)
    add_exception_handlers(app)

    async def override_current_user() -> User:
        return sample_user

    async def override_copy_usecase() -> CopyModelAnnotationUseCase:
        return mock_copy_usecase

    app.dependency_overrides[get_current_user] = override_current_user
    app.dependency_overrides[get_copy_model_annotation_usecase] = override_copy_usecase

    client = make_http_test_client(app)
    response = client.post(
        "/api/models/annotations/copy",
        json={
            "source_canonical_model_key": "mk1:source:aaaaaaaaaaaa",
            "target_canonical_model_keys": ["mk1:target:bbbbbbbbbbbb"],
        },
    )

    assert response.status_code == 200
    payload = validate_json_object(response.json())
    assert payload["source_canonical_model_key"] == "mk1:source:aaaaaaaaaaaa"
    assert payload["copied_targets"][0]["target_canonical_model_key"] == "mk1:target:bbbbbbbbbbbb"
