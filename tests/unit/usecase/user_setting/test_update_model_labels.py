"""Tests for model label updates in UpdateUserSettingUseCase."""

import uuid

import pytest
from pydantic import ValidationError

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.model_setting import (
    ModelLabelDefinition,
    ModelLabelDefinitionUpdate,
    ModelLabelGroupDefinition,
    ModelLabelGroupDefinitionUpdate,
    ModelLabelMerge,
    ModelSetting,
    ModelSettingUpdate,
)
from filomesa.domain.value_objects.system_config import ClientImageResizePolicy, MediaSettings
from filomesa.domain.value_objects.user_setting import UserSetting
from filomesa.usecase.user_setting_labels import (
    apply_model_label_definitions,
    apply_model_label_group_definitions,
    delete_model_label_groups,
    merge_model_labels,
)
from filomesa.usecase.user_setting_update import (
    UpdateUserSettingUseCase,
    UpdateUserSettingUseCaseRequest,
)
from tests.unit.stubs.unit_of_work import StubUnitOfWork


@pytest.fixture
def uow() -> StubUnitOfWork:
    return StubUnitOfWork()


@pytest.fixture
def use_case(uow: StubUnitOfWork) -> UpdateUserSettingUseCase:
    return UpdateUserSettingUseCase(
        unit_of_work=uow,
        media_settings=MediaSettings(client_image_resize_policy=ClientImageResizePolicy.USER_CONFIGURABLE),
        pending_retention_seconds=24 * 3600,
    )


@pytest.fixture
def user_id() -> uuid.UUID:
    return uuid.UUID("00000000-0000-0000-0000-000000000001")


@pytest.mark.asyncio
async def test_update_model_label_definition_renames_without_rewriting_annotations(
    use_case: UpdateUserSettingUseCase,
    uow: StubUnitOfWork,
    user_id: uuid.UUID,
) -> None:
    uow._user_setting_query._settings[user_id] = UserSetting(
        user_id=user_id,
        model_preferences={
            "mk1:gpt-4:aaaaaaaa": ModelSetting(notes="keep", label_ids=["ml_quality1"]),
        },
        model_label_definitions={
            "ml_quality1": ModelLabelDefinition(label_id="ml_quality1", name="Old", icon="old"),
        },
    )

    result = await use_case.execute(
        UpdateUserSettingUseCaseRequest(
            user_id=user_id,
            model_label_definitions={
                "ml_quality1": ModelLabelDefinitionUpdate(name="Quality", icon="heart", group_id="mlg_quality1")
            },
            model_label_group_definitions={
                "mlg_quality1": ModelLabelGroupDefinitionUpdate(name="Quality", color="#ff00cc")
            },
        )
    )

    assert result.setting.model_label_definitions is not None
    definition = result.setting.model_label_definitions["ml_quality1"]
    assert definition.name == "Quality"
    assert definition.icon == "heart"
    assert definition.group_id == "mlg_quality1"
    assert result.setting.model_label_group_definitions is not None
    assert result.setting.model_label_group_definitions["mlg_quality1"].color == "#ff00cc"
    assert result.setting.model_preferences is not None
    assert result.setting.model_preferences["mk1:gpt-4:aaaaaaaa"].label_ids == ["ml_quality1"]


@pytest.mark.asyncio
async def test_update_model_label_definition_allows_icon_only_label(
    use_case: UpdateUserSettingUseCase,
    uow: StubUnitOfWork,
    user_id: uuid.UUID,
) -> None:
    uow._user_setting_query._settings[user_id] = UserSetting(user_id=user_id)

    result = await use_case.execute(
        UpdateUserSettingUseCaseRequest(
            user_id=user_id,
            model_label_definitions={
                "ml_icon01": ModelLabelDefinitionUpdate(name="", icon="star"),
            },
        )
    )

    assert result.setting.model_label_definitions is not None
    definition = result.setting.model_label_definitions["ml_icon01"]
    assert definition.name == ""
    assert definition.icon == "star"


def test_model_label_definition_requires_name_or_icon() -> None:
    with pytest.raises(ValidationError):
        ModelLabelDefinition(label_id="ml_empty1", name="", icon="")


def test_model_label_definition_update_rejects_clearing_last_visible_content() -> None:
    update = ModelLabelDefinitionUpdate(name="", icon="")

    with pytest.raises(ValidationError):
        update.to_domain("ml_empty1", ModelLabelDefinition(label_id="ml_empty1", name="Visible"))


@pytest.mark.asyncio
async def test_delete_model_label_removes_definition_and_annotation_references(
    use_case: UpdateUserSettingUseCase,
    uow: StubUnitOfWork,
    user_id: uuid.UUID,
) -> None:
    uow._user_setting_query._settings[user_id] = UserSetting(
        user_id=user_id,
        model_preferences={
            "mk1:gpt-4:aaaaaaaa": ModelSetting(label_ids=["ml_quality1", "ml_fast001"]),
        },
        model_label_definitions={
            "ml_quality1": ModelLabelDefinition(label_id="ml_quality1", name="Quality"),
            "ml_fast001": ModelLabelDefinition(label_id="ml_fast001", name="Fast"),
        },
    )

    result = await use_case.execute(
        UpdateUserSettingUseCaseRequest(user_id=user_id, delete_model_label_ids=["ml_fast001"])
    )

    assert result.setting.model_label_definitions is not None
    assert set(result.setting.model_label_definitions) == {"ml_quality1"}
    assert result.setting.model_preferences is not None
    assert result.setting.model_preferences["mk1:gpt-4:aaaaaaaa"].label_ids == ["ml_quality1"]


@pytest.mark.asyncio
async def test_delete_model_label_group_clears_label_group_references(
    use_case: UpdateUserSettingUseCase,
    uow: StubUnitOfWork,
    user_id: uuid.UUID,
) -> None:
    uow._user_setting_query._settings[user_id] = UserSetting(
        user_id=user_id,
        model_label_definitions={
            "ml_quality1": ModelLabelDefinition(label_id="ml_quality1", name="Quality", group_id="mlg_quality1"),
        },
        model_label_group_definitions={
            "mlg_quality1": ModelLabelGroupDefinition(group_id="mlg_quality1", name="Quality", color="#ff00cc"),
        },
    )

    result = await use_case.execute(
        UpdateUserSettingUseCaseRequest(user_id=user_id, delete_model_label_group_ids=["mlg_quality1"])
    )

    assert result.setting.model_label_group_definitions == {}
    assert result.setting.model_label_definitions is not None
    assert result.setting.model_label_definitions["ml_quality1"].group_id is None


@pytest.mark.asyncio
async def test_merge_model_label_moves_annotations_to_target_and_deletes_sources(
    use_case: UpdateUserSettingUseCase,
    uow: StubUnitOfWork,
    user_id: uuid.UUID,
) -> None:
    uow._user_setting_query._settings[user_id] = UserSetting(
        user_id=user_id,
        model_preferences={
            "mk1:gpt-4:aaaaaaaa": ModelSetting(label_ids=["ml_quality1", "ml_fast001"]),
            "mk1:gpt-3.5:bbbbbbbb": ModelSetting(label_ids=["ml_fast001"]),
        },
        model_label_definitions={
            "ml_quality1": ModelLabelDefinition(label_id="ml_quality1", name="Quality"),
            "ml_fast001": ModelLabelDefinition(label_id="ml_fast001", name="Fast"),
        },
    )

    result = await use_case.execute(
        UpdateUserSettingUseCaseRequest(
            user_id=user_id,
            merge_model_labels=[
                ModelLabelMerge(source_label_ids=["ml_fast001"], target_label_id="ml_quality1"),
            ],
        )
    )

    assert result.setting.model_label_definitions is not None
    assert set(result.setting.model_label_definitions) == {"ml_quality1"}
    assert result.setting.model_preferences is not None
    assert result.setting.model_preferences["mk1:gpt-4:aaaaaaaa"].label_ids == ["ml_quality1"]
    assert result.setting.model_preferences["mk1:gpt-3.5:bbbbbbbb"].label_ids == ["ml_quality1"]


@pytest.mark.asyncio
async def test_merge_model_label_preserves_existing_non_source_label_once(
    use_case: UpdateUserSettingUseCase,
    uow: StubUnitOfWork,
    user_id: uuid.UUID,
) -> None:
    uow._user_setting_query._settings[user_id] = UserSetting(
        user_id=user_id,
        model_preferences={
            "mk1:gpt-4:aaaaaaaa": ModelSetting.model_construct(label_ids=["ml_keep001", "ml_keep001", "ml_source1"]),
        },
        model_label_definitions={
            "ml_target1": ModelLabelDefinition(label_id="ml_target1", name="Target"),
            "ml_source1": ModelLabelDefinition(label_id="ml_source1", name="Source"),
            "ml_keep001": ModelLabelDefinition(label_id="ml_keep001", name="Keep"),
        },
    )

    result = await use_case.execute(
        UpdateUserSettingUseCaseRequest(
            user_id=user_id,
            merge_model_labels=[
                ModelLabelMerge(source_label_ids=["ml_source1"], target_label_id="ml_target1"),
            ],
        )
    )

    assert result.setting.model_preferences is not None
    assert result.setting.model_preferences["mk1:gpt-4:aaaaaaaa"].label_ids == ["ml_keep001", "ml_target1"]


def test_model_setting_rejects_duplicate_label_ids() -> None:
    with pytest.raises(ValidationError):
        ModelSetting(label_ids=["ml_quality1", "ml_quality1"])


def test_model_setting_update_clears_nullable_fields() -> None:
    update = ModelSettingUpdate(alias=None, notes=None, label_ids=None, favorite=None)

    result = update.to_domain(
        ModelSetting(
            alias="existing",
            notes="existing notes",
            label_ids=["ml_quality1"],
            favorite=True,
        )
    )

    assert result.alias is None
    assert result.notes == ""
    assert result.label_ids == []
    assert result.favorite is False


def test_model_setting_update_returns_existing_when_no_fields() -> None:
    existing = ModelSetting(notes="keep", label_ids=["ml_quality1"])
    update = ModelSettingUpdate()

    result = update.to_domain(existing)

    assert result is existing


def test_apply_model_label_definitions_clears_when_updates_is_none(user_id: uuid.UUID) -> None:
    setting = UserSetting(
        user_id=user_id,
        model_label_definitions={"ml_old001": ModelLabelDefinition(label_id="ml_old001", name="Old")},
    )

    result = apply_model_label_definitions(setting, None)

    assert result.model_label_definitions is None


def test_apply_model_label_group_definitions_clears_when_updates_is_none(user_id: uuid.UUID) -> None:
    setting = UserSetting(
        user_id=user_id,
        model_label_group_definitions={
            "mlg_old001": ModelLabelGroupDefinition(group_id="mlg_old001", name="Old", color="#ff00cc")
        },
    )

    result = apply_model_label_group_definitions(setting, None)

    assert result.model_label_group_definitions is None


def test_delete_model_label_groups_rejects_null_group_ids(user_id: uuid.UUID) -> None:
    with pytest.raises(AppException) as exc_info:
        delete_model_label_groups(UserSetting(user_id=user_id), None)

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


def test_merge_model_labels_rejects_null_commands(user_id: uuid.UUID) -> None:
    with pytest.raises(AppException) as exc_info:
        merge_model_labels(UserSetting(user_id=user_id), None)

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID


def test_merge_model_labels_rejects_missing_target_label(user_id: uuid.UUID) -> None:
    setting = UserSetting(
        user_id=user_id,
        model_label_definitions={"ml_source1": ModelLabelDefinition(label_id="ml_source1", name="Source")},
    )

    with pytest.raises(AppException) as exc_info:
        merge_model_labels(setting, [ModelLabelMerge(source_label_ids=["ml_source1"], target_label_id="ml_missing")])

    assert exc_info.value.error_code == ValidationErrorCode.FIELD_INVALID
