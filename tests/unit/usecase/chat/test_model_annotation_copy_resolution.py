"""Tests for model annotation copy source and destination resolution."""

from __future__ import annotations

import uuid

import pytest

from filomesa.domain.errors.codes import ProviderErrorCode, ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.model_annotation_copy import ModelAnnotationCopyRequest
from filomesa.domain.value_objects.model_identity import build_model_annotation_key
from filomesa.domain.value_objects.model_setting import ModelSetting
from filomesa.domain.value_objects.provider_model import ProviderModel as Model
from filomesa.domain.value_objects.user_setting import UserSetting
from filomesa.usecase.chat.model_annotation_copy import (
    CopyModelAnnotationUseCase,
    CopyModelAnnotationUseCaseRequest,
)
from tests.factories.provider_registry import make_provider_registry
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.chat.model_annotation_copy_helpers import StubProvider, registry_with_provider


@pytest.mark.asyncio
async def test_annotation_copy_rejects_stale_source_annotation() -> None:
    user_id = uuid.uuid4()
    uow = StubUnitOfWork()
    uow._user_setting_query._settings[user_id] = UserSetting(user_id=user_id)

    with pytest.raises(AppException) as exc_info:
        await CopyModelAnnotationUseCase(uow, make_provider_registry()).execute(
            CopyModelAnnotationUseCaseRequest(
                user_id=user_id,
                command=ModelAnnotationCopyRequest(
                    source_canonical_model_key="mk1:gpt-4o:aaaaaaaaaaaa",
                    target_canonical_model_keys=["mk1:gpt-4o:bbbbbbbbbbbb"],
                ),
            )
        )

    assert exc_info.value.error_code == ValidationErrorCode.MODEL_ANNOTATION_SOURCE_NOT_FOUND


@pytest.mark.asyncio
async def test_annotation_copy_allows_available_destination_without_existing_annotation() -> None:
    user_id = uuid.uuid4()
    source_key = "mk1:gpt-4o:aaaaaaaaaaaa"
    target_key = build_model_annotation_key("p1/new-model")
    uow = StubUnitOfWork()
    uow._user_setting_query._settings[user_id] = UserSetting(
        user_id=user_id,
        model_preferences={source_key: ModelSetting(notes="source notes", favorite=True)},
    )

    result = await CopyModelAnnotationUseCase(
        uow,
        registry_with_provider(
            "p1",
            StubProvider([object(), Model(id="new-model", created=123456, object="model", owned_by="test")]),
        ),
    ).execute(
        CopyModelAnnotationUseCaseRequest(
            user_id=user_id,
            command=ModelAnnotationCopyRequest(
                source_canonical_model_key=source_key,
                target_canonical_model_keys=[target_key],
            ),
        )
    )

    assert result.setting.model_preferences is not None
    assert result.setting.model_preferences[target_key].notes == "source notes"


@pytest.mark.asyncio
async def test_annotation_copy_rejects_unknown_destination() -> None:
    user_id = uuid.uuid4()
    source_key = "mk1:gpt-4o:aaaaaaaaaaaa"
    uow = StubUnitOfWork()
    uow._user_setting_query._settings[user_id] = UserSetting(
        user_id=user_id,
        model_preferences={source_key: ModelSetting(notes="source notes")},
    )

    with pytest.raises(AppException) as exc_info:
        await CopyModelAnnotationUseCase(uow, make_provider_registry()).execute(
            CopyModelAnnotationUseCaseRequest(
                user_id=user_id,
                command=ModelAnnotationCopyRequest(
                    source_canonical_model_key=source_key,
                    target_canonical_model_keys=["mk1:unknown:bbbbbbbbbbbb"],
                ),
            )
        )

    assert exc_info.value.error_code == ValidationErrorCode.MODEL_ANNOTATION_DESTINATION_NOT_FOUND


@pytest.mark.asyncio
async def test_annotation_copy_uses_default_setting_when_user_has_no_setting() -> None:
    user_id = uuid.uuid4()

    with pytest.raises(AppException) as exc_info:
        await CopyModelAnnotationUseCase(StubUnitOfWork(), make_provider_registry()).execute(
            CopyModelAnnotationUseCaseRequest(
                user_id=user_id,
                command=ModelAnnotationCopyRequest(
                    source_canonical_model_key="mk1:gpt-4o:aaaaaaaaaaaa",
                    target_canonical_model_keys=["mk1:gpt-4o:bbbbbbbbbbbb"],
                ),
            )
        )

    assert exc_info.value.error_code == ValidationErrorCode.MODEL_ANNOTATION_SOURCE_NOT_FOUND


@pytest.mark.asyncio
async def test_annotation_copy_ignores_provider_errors_when_resolving_available_destinations() -> None:
    user_id = uuid.uuid4()
    source_key = "mk1:gpt-4o:aaaaaaaaaaaa"
    target_key = build_model_annotation_key("ok/new-model")
    uow = StubUnitOfWork()
    uow._user_setting_query._settings[user_id] = UserSetting(
        user_id=user_id,
        model_preferences={source_key: ModelSetting(notes="source notes")},
    )
    registry = registry_with_provider(
        "broken",
        StubProvider(error=AppException(ProviderErrorCode.PROVIDER_INACTIVE, "Provider is inactive")),
    )
    registry.register("ok", StubProvider([Model(id="new-model", created=123456, object="model", owned_by="test")]))

    result = await CopyModelAnnotationUseCase(uow, registry).execute(
        CopyModelAnnotationUseCaseRequest(
            user_id=user_id,
            command=ModelAnnotationCopyRequest(
                source_canonical_model_key=source_key,
                target_canonical_model_keys=[target_key],
            ),
        )
    )

    assert result.setting.model_preferences is not None
    assert result.setting.model_preferences[target_key].notes == "source notes"
