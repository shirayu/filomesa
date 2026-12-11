"""Tests for the media cleanup policy setting field application."""

import uuid

import pytest

from filomesa.domain.errors.codes import ValidationErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.media_cleanup_policy import (
    MediaCleanupMode,
    SystemMediaCleanupPolicy,
    UserMediaCleanupPolicy,
)
from filomesa.domain.value_objects.system_config import ClientImageResizePolicy, MediaSettings, SystemConfig
from filomesa.domain.value_objects.user_setting import UserSetting
from filomesa.domain.value_objects.user_setting_enums import Timezone
from filomesa.usecase.user_setting_update import UpdateUserSettingUseCase, UpdateUserSettingUseCaseRequest
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.stubs.user_setting_repositories import StubUserSettingCommandRepository


class RecordingUserSettingCommandRepository(StubUserSettingCommandRepository):
    """Command repository that records upserts and returns a distinct stored entity."""

    def __init__(self, uow: StubUnitOfWork, stored_timezone: Timezone) -> None:
        super().__init__(uow._user_setting_query)
        self.upserted: list[UserSetting] = []
        self._stored_timezone = stored_timezone

    async def upsert(self, setting: UserSetting) -> UserSetting:
        self.upserted.append(setting)
        return setting.model_copy(
            update={"display": setting.display.model_copy(update={"timezone": self._stored_timezone})}
        )


def _use_case(uow: StubUnitOfWork) -> UpdateUserSettingUseCase:
    return UpdateUserSettingUseCase(
        unit_of_work=uow,
        media_settings=MediaSettings(client_image_resize_policy=ClientImageResizePolicy.USER_CONFIGURABLE),
        pending_retention_seconds=24 * 3600,
    )


@pytest.mark.asyncio
async def test_update_media_cleanup_policy_is_applied_to_media_cleanup_group() -> None:
    """Setting media_cleanup_policy updates the nested media_cleanup group, not a top-level field."""
    use_case = UpdateUserSettingUseCase(
        unit_of_work=StubUnitOfWork(),
        media_settings=MediaSettings(client_image_resize_policy=ClientImageResizePolicy.USER_CONFIGURABLE),
        pending_retention_seconds=24 * 3600,
    )

    result = await use_case.execute(
        UpdateUserSettingUseCaseRequest(
            user_id=uuid.uuid4(),
            media_cleanup_policy=UserMediaCleanupPolicy(mode=MediaCleanupMode.IMMEDIATE),
        ),
    )

    assert result.setting.media_cleanup.media_cleanup_policy.mode == MediaCleanupMode.IMMEDIATE


@pytest.mark.asyncio
async def test_media_cleanup_policy_unset_leaves_existing_setting_unchanged() -> None:
    """Omitting media_cleanup_policy from the request preserves the previously stored value."""
    uow = StubUnitOfWork()
    use_case = UpdateUserSettingUseCase(
        unit_of_work=uow,
        media_settings=MediaSettings(client_image_resize_policy=ClientImageResizePolicy.USER_CONFIGURABLE),
        pending_retention_seconds=24 * 3600,
    )
    user_id = uuid.uuid4()

    await use_case.execute(
        UpdateUserSettingUseCaseRequest(
            user_id=user_id,
            media_cleanup_policy=UserMediaCleanupPolicy(mode=MediaCleanupMode.IMMEDIATE),
        ),
    )
    result = await use_case.execute(
        UpdateUserSettingUseCaseRequest(user_id=user_id, timezone=Timezone.UTC),
    )

    assert result.setting.media_cleanup.media_cleanup_policy.mode == MediaCleanupMode.IMMEDIATE


@pytest.mark.asyncio
async def test_update_rejects_delayed_policy_under_never_without_upsert_or_commit() -> None:
    """A disallowed delayed policy fails with FIELD_INVALID before anything is saved."""
    uow = StubUnitOfWork()
    uow._system_config._config = SystemConfig(  # pyright: ignore[reportAttributeAccessIssue]  # test accesses stub's private field directly
        media_cleanup_policy=SystemMediaCleanupPolicy(mode=MediaCleanupMode.NEVER)
    )
    repo = RecordingUserSettingCommandRepository(uow, Timezone.UTC)
    uow._user_setting_command = repo

    with pytest.raises(AppException) as exc_info:
        await _use_case(uow).execute(
            UpdateUserSettingUseCaseRequest(
                user_id=uuid.uuid4(),
                media_cleanup_policy=UserMediaCleanupPolicy(mode=MediaCleanupMode.DELAYED, delayed_seconds=3600),
            ),
        )

    assert exc_info.value.error_code is ValidationErrorCode.FIELD_INVALID
    assert repo.upserted == []
    uow.assert_not_committed()


@pytest.mark.asyncio
async def test_update_builds_response_from_repository_returned_entity() -> None:
    """The response carries the repository-returned entity and fields derived from it, not the pre-save one."""
    uow = StubUnitOfWork()
    repo = RecordingUserSettingCommandRepository(uow, Timezone.UTC)
    uow._user_setting_command = repo

    result = await _use_case(uow).execute(
        UpdateUserSettingUseCaseRequest(
            user_id=uuid.uuid4(),
            timezone=Timezone.LOCALTIME,
            media_cleanup_policy=UserMediaCleanupPolicy(mode=MediaCleanupMode.IMMEDIATE),
        ),
    )

    assert repo.upserted[0].display.timezone == Timezone.LOCALTIME
    assert result.setting.display.timezone == Timezone.UTC
    assert result.setting.media_cleanup.media_cleanup_policy.mode == MediaCleanupMode.IMMEDIATE
    assert result.media_cleanup_policy_effective.mode == MediaCleanupMode.IMMEDIATE
    assert result.media_cleanup_policy_admin.mode == MediaCleanupMode.NEVER
    assert result.client_image_resize_policy == ClientImageResizePolicy.USER_CONFIGURABLE
    assert result.temporary_attachment_retention_hours == 24
    uow.assert_committed()
