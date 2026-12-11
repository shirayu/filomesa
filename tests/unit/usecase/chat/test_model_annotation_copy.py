"""Tests for model annotation copy use cases."""

from __future__ import annotations

import uuid

import pytest

from filomesa.domain.value_objects.model_annotation_copy import (
    ModelAnnotationCopyConflictPolicy,
    ModelAnnotationCopyRequest,
    ModelAnnotationCopySourceKind,
    ModelAnnotationField,
)
from filomesa.domain.value_objects.model_setting import ModelLabelDefinition, ModelSetting
from filomesa.domain.value_objects.user_setting import UserSetting
from filomesa.usecase.chat.model_annotation_copy import (
    CopyModelAnnotationUseCase,
    CopyModelAnnotationUseCaseRequest,
)
from tests.factories.provider_registry import make_provider_registry
from tests.unit.stubs.unit_of_work import StubUnitOfWork


@pytest.mark.asyncio
async def test_annotation_copy_merges_annotation_fields_without_persisted_mapping() -> None:
    user_id = uuid.uuid4()
    source_key = "mk1:gpt-4o:aaaaaaaaaaaa"
    target_key = "mk1:gpt-4o:bbbbbbbbbbbb"
    uow = StubUnitOfWork()
    uow._user_setting_query._settings[user_id] = UserSetting(
        user_id=user_id,
        model_preferences={
            source_key: ModelSetting(
                alias="old alias",
                notes="old notes",
                label_ids=["ml_fast01", "ml_deleted"],
                favorite=True,
            ),
            target_key: ModelSetting(notes="", label_ids=["ml_good01"], favorite=False),
        },
        model_label_definitions={
            "ml_fast01": ModelLabelDefinition(label_id="ml_fast01", name="Fast"),
            "ml_good01": ModelLabelDefinition(label_id="ml_good01", name="Good"),
        },
    )

    result = await CopyModelAnnotationUseCase(uow, make_provider_registry()).execute(
        CopyModelAnnotationUseCaseRequest(
            user_id=user_id,
            command=ModelAnnotationCopyRequest(
                source_canonical_model_key=source_key,
                target_canonical_model_keys=[target_key],
                source_kind=ModelAnnotationCopySourceKind.ISOLATED,
                conflict_policy=ModelAnnotationCopyConflictPolicy.MERGE,
            ),
        )
    )

    assert result.setting.model_preferences is not None
    target_annotation = result.setting.model_preferences[target_key]
    assert target_annotation.alias == "old alias"
    assert target_annotation.notes == "old notes"
    assert target_annotation.label_ids == ["ml_good01", "ml_fast01"]
    assert target_annotation.favorite is True
    assert result.result.source_canonical_model_key == source_key
    assert result.result.source_kind == "isolated"
    assert result.result.copied_targets[0].target_canonical_model_key == target_key


@pytest.mark.asyncio
async def test_annotation_copy_does_not_copy_label_ids_without_definitions() -> None:
    user_id = uuid.uuid4()
    source_key = "mk1:gpt-4o:aaaaaaaaaaaa"
    target_key = "mk1:gpt-4o:bbbbbbbbbbbb"
    uow = StubUnitOfWork()
    uow._user_setting_query._settings[user_id] = UserSetting(
        user_id=user_id,
        model_preferences={
            source_key: ModelSetting(label_ids=["ml_stale1"]),
            target_key: ModelSetting(label_ids=[]),
        },
        model_label_definitions=None,
    )

    result = await CopyModelAnnotationUseCase(uow, make_provider_registry()).execute(
        CopyModelAnnotationUseCaseRequest(
            user_id=user_id,
            command=ModelAnnotationCopyRequest(
                source_canonical_model_key=source_key,
                target_canonical_model_keys=[target_key],
                fields=[ModelAnnotationField.LABEL_IDS],
            ),
        )
    )

    assert result.setting.model_preferences is not None
    assert result.setting.model_preferences[target_key].label_ids == []


@pytest.mark.asyncio
async def test_annotation_copy_overwrite_replaces_selected_fields() -> None:
    user_id = uuid.uuid4()
    source_key = "mk1:gpt-4o:aaaaaaaaaaaa"
    target_key = "mk1:gpt-4o:bbbbbbbbbbbb"
    uow = StubUnitOfWork()
    uow._user_setting_query._settings[user_id] = UserSetting(
        user_id=user_id,
        model_preferences={
            source_key: ModelSetting(notes="source notes"),
            target_key: ModelSetting(notes="target notes"),
        },
    )

    result = await CopyModelAnnotationUseCase(uow, make_provider_registry()).execute(
        CopyModelAnnotationUseCaseRequest(
            user_id=user_id,
            command=ModelAnnotationCopyRequest(
                source_canonical_model_key=source_key,
                target_canonical_model_keys=[target_key],
                fields=[ModelAnnotationField.NOTES],
                conflict_policy=ModelAnnotationCopyConflictPolicy.OVERWRITE,
            ),
        )
    )

    assert result.setting.model_preferences is not None
    target_annotation = result.setting.model_preferences[target_key]
    assert target_annotation.notes == "source notes"


@pytest.mark.asyncio
async def test_annotation_copy_skip_keeps_existing_target_values() -> None:
    user_id = uuid.uuid4()
    source_key = "mk1:gpt-4o:aaaaaaaaaaaa"
    target_key = "mk1:gpt-4o:bbbbbbbbbbbb"
    uow = StubUnitOfWork()
    uow._user_setting_query._settings[user_id] = UserSetting(
        user_id=user_id,
        model_preferences={
            source_key: ModelSetting(notes="source notes", favorite=True),
            target_key: ModelSetting(notes="target notes", favorite=False),
        },
    )

    result = await CopyModelAnnotationUseCase(uow, make_provider_registry()).execute(
        CopyModelAnnotationUseCaseRequest(
            user_id=user_id,
            command=ModelAnnotationCopyRequest(
                source_canonical_model_key=source_key,
                target_canonical_model_keys=[target_key],
                fields=[ModelAnnotationField.NOTES, ModelAnnotationField.FAVORITE],
                conflict_policy=ModelAnnotationCopyConflictPolicy.SKIP,
            ),
        )
    )

    assert result.setting.model_preferences is not None
    target_annotation = result.setting.model_preferences[target_key]
    assert target_annotation.notes == "target notes"
    assert target_annotation.favorite is False


@pytest.mark.asyncio
async def test_annotation_copy_with_no_selected_fields_keeps_target_annotation_unchanged() -> None:
    user_id = uuid.uuid4()
    source_key = "mk1:gpt-4o:aaaaaaaaaaaa"
    target_key = "mk1:gpt-4o:bbbbbbbbbbbb"
    target_annotation = ModelSetting(alias="target alias", notes="target notes", favorite=False)
    uow = StubUnitOfWork()
    uow._user_setting_query._settings[user_id] = UserSetting(
        user_id=user_id,
        model_preferences={
            source_key: ModelSetting(alias="source alias", notes="source notes", favorite=True),
            target_key: target_annotation,
        },
    )

    result = await CopyModelAnnotationUseCase(uow, make_provider_registry()).execute(
        CopyModelAnnotationUseCaseRequest(
            user_id=user_id,
            command=ModelAnnotationCopyRequest(
                source_canonical_model_key=source_key,
                target_canonical_model_keys=[target_key],
                fields=[],
            ),
        )
    )

    assert result.setting.model_preferences is not None
    assert result.setting.model_preferences[target_key] == target_annotation


@pytest.mark.asyncio
async def test_annotation_copy_skip_copies_optional_text_when_target_is_empty() -> None:
    user_id = uuid.uuid4()
    source_key = "mk1:gpt-4o:aaaaaaaaaaaa"
    target_key = "mk1:gpt-4o:bbbbbbbbbbbb"
    uow = StubUnitOfWork()
    uow._user_setting_query._settings[user_id] = UserSetting(
        user_id=user_id,
        model_preferences={
            source_key: ModelSetting(alias="source alias"),
            target_key: ModelSetting(alias=""),
        },
    )

    result = await CopyModelAnnotationUseCase(uow, make_provider_registry()).execute(
        CopyModelAnnotationUseCaseRequest(
            user_id=user_id,
            command=ModelAnnotationCopyRequest(
                source_canonical_model_key=source_key,
                target_canonical_model_keys=[target_key],
                fields=[ModelAnnotationField.ALIAS],
                conflict_policy=ModelAnnotationCopyConflictPolicy.SKIP,
            ),
        )
    )

    assert result.setting.model_preferences is not None
    assert result.setting.model_preferences[target_key].alias == "source alias"


@pytest.mark.asyncio
async def test_annotation_copy_overwrite_allows_clearing_optional_text() -> None:
    user_id = uuid.uuid4()
    source_key = "mk1:gpt-4o:aaaaaaaaaaaa"
    target_key = "mk1:gpt-4o:bbbbbbbbbbbb"
    uow = StubUnitOfWork()
    uow._user_setting_query._settings[user_id] = UserSetting(
        user_id=user_id,
        model_preferences={
            source_key: ModelSetting(alias=None),
            target_key: ModelSetting(alias="target alias"),
        },
    )

    result = await CopyModelAnnotationUseCase(uow, make_provider_registry()).execute(
        CopyModelAnnotationUseCaseRequest(
            user_id=user_id,
            command=ModelAnnotationCopyRequest(
                source_canonical_model_key=source_key,
                target_canonical_model_keys=[target_key],
                fields=[ModelAnnotationField.ALIAS],
                conflict_policy=ModelAnnotationCopyConflictPolicy.OVERWRITE,
            ),
        )
    )

    assert result.setting.model_preferences is not None
    assert result.setting.model_preferences[target_key].alias is None


@pytest.mark.asyncio
async def test_annotation_copy_skip_keeps_existing_optional_text() -> None:
    user_id = uuid.uuid4()
    source_key = "mk1:gpt-4o:aaaaaaaaaaaa"
    target_key = "mk1:gpt-4o:bbbbbbbbbbbb"
    uow = StubUnitOfWork()
    uow._user_setting_query._settings[user_id] = UserSetting(
        user_id=user_id,
        model_preferences={
            source_key: ModelSetting(alias="source alias"),
            target_key: ModelSetting(alias="target alias"),
        },
    )

    result = await CopyModelAnnotationUseCase(uow, make_provider_registry()).execute(
        CopyModelAnnotationUseCaseRequest(
            user_id=user_id,
            command=ModelAnnotationCopyRequest(
                source_canonical_model_key=source_key,
                target_canonical_model_keys=[target_key],
                fields=[ModelAnnotationField.ALIAS],
                conflict_policy=ModelAnnotationCopyConflictPolicy.SKIP,
            ),
        )
    )

    assert result.setting.model_preferences is not None
    assert result.setting.model_preferences[target_key].alias == "target alias"


@pytest.mark.asyncio
async def test_annotation_copy_overwrite_and_skip_label_ids() -> None:
    user_id = uuid.uuid4()
    source_key = "mk1:gpt-4o:aaaaaaaaaaaa"
    overwrite_target_key = "mk1:gpt-4o:bbbbbbbbbbbb"
    skip_target_key = "mk1:gpt-4o:cccccccccccc"
    uow = StubUnitOfWork()
    uow._user_setting_query._settings[user_id] = UserSetting(
        user_id=user_id,
        model_preferences={
            source_key: ModelSetting(label_ids=["ml_source1"]),
            overwrite_target_key: ModelSetting(label_ids=["ml_old001"]),
            skip_target_key: ModelSetting(label_ids=["ml_keep01"]),
        },
        model_label_definitions={
            "ml_source1": ModelLabelDefinition(label_id="ml_source1", name="Source"),
            "ml_old001": ModelLabelDefinition(label_id="ml_old001", name="Old"),
            "ml_keep01": ModelLabelDefinition(label_id="ml_keep01", name="Keep"),
        },
    )

    overwrite = await CopyModelAnnotationUseCase(uow, make_provider_registry()).execute(
        CopyModelAnnotationUseCaseRequest(
            user_id=user_id,
            command=ModelAnnotationCopyRequest(
                source_canonical_model_key=source_key,
                target_canonical_model_keys=[overwrite_target_key],
                fields=[ModelAnnotationField.LABEL_IDS],
                conflict_policy=ModelAnnotationCopyConflictPolicy.OVERWRITE,
            ),
        )
    )
    skip = await CopyModelAnnotationUseCase(uow, make_provider_registry()).execute(
        CopyModelAnnotationUseCaseRequest(
            user_id=user_id,
            command=ModelAnnotationCopyRequest(
                source_canonical_model_key=source_key,
                target_canonical_model_keys=[skip_target_key],
                fields=[ModelAnnotationField.LABEL_IDS],
                conflict_policy=ModelAnnotationCopyConflictPolicy.SKIP,
            ),
        )
    )

    assert overwrite.setting.model_preferences is not None
    assert overwrite.setting.model_preferences[overwrite_target_key].label_ids == ["ml_source1"]
    assert skip.setting.model_preferences is not None
    assert skip.setting.model_preferences[skip_target_key].label_ids == ["ml_keep01"]


@pytest.mark.asyncio
async def test_annotation_copy_merge_label_ids_skips_existing_label() -> None:
    user_id = uuid.uuid4()
    source_key = "mk1:gpt-4o:aaaaaaaaaaaa"
    target_key = "mk1:gpt-4o:bbbbbbbbbbbb"
    uow = StubUnitOfWork()
    uow._user_setting_query._settings[user_id] = UserSetting(
        user_id=user_id,
        model_preferences={
            source_key: ModelSetting(label_ids=["ml_keep01", "ml_new001"]),
            target_key: ModelSetting(label_ids=["ml_keep01"]),
        },
        model_label_definitions={
            "ml_keep01": ModelLabelDefinition(label_id="ml_keep01", name="Keep"),
            "ml_new001": ModelLabelDefinition(label_id="ml_new001", name="New"),
        },
    )

    result = await CopyModelAnnotationUseCase(uow, make_provider_registry()).execute(
        CopyModelAnnotationUseCaseRequest(
            user_id=user_id,
            command=ModelAnnotationCopyRequest(
                source_canonical_model_key=source_key,
                target_canonical_model_keys=[target_key],
                fields=[ModelAnnotationField.LABEL_IDS],
                conflict_policy=ModelAnnotationCopyConflictPolicy.MERGE,
            ),
        )
    )

    assert result.setting.model_preferences is not None
    assert result.setting.model_preferences[target_key].label_ids == ["ml_keep01", "ml_new001"]


@pytest.mark.asyncio
async def test_annotation_copy_overwrite_favorite() -> None:
    user_id = uuid.uuid4()
    source_key = "mk1:gpt-4o:aaaaaaaaaaaa"
    target_key = "mk1:gpt-4o:bbbbbbbbbbbb"
    uow = StubUnitOfWork()
    uow._user_setting_query._settings[user_id] = UserSetting(
        user_id=user_id,
        model_preferences={
            source_key: ModelSetting(favorite=True),
            target_key: ModelSetting(favorite=False),
        },
    )

    result = await CopyModelAnnotationUseCase(uow, make_provider_registry()).execute(
        CopyModelAnnotationUseCaseRequest(
            user_id=user_id,
            command=ModelAnnotationCopyRequest(
                source_canonical_model_key=source_key,
                target_canonical_model_keys=[target_key],
                fields=[ModelAnnotationField.FAVORITE],
                conflict_policy=ModelAnnotationCopyConflictPolicy.OVERWRITE,
            ),
        )
    )

    assert result.setting.model_preferences is not None
    assert result.setting.model_preferences[target_key].favorite is True
