"""Get user setting use case."""

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.identifiers import DurationSeconds, UserId
from filomesa.domain.value_objects.media_cleanup_policy import derive_effective_media_cleanup_policy
from filomesa.domain.value_objects.system_config import MediaSettings, SystemConfig
from filomesa.domain.value_objects.user_setting import UserSetting
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest
from filomesa.usecase.user_setting_common import UserSettingSnapshotResponse, build_user_setting_snapshot


class GetUserSettingUseCaseRequest(UseCaseRequest):
    """Get user setting request."""

    user_id: UserId


class GetUserSettingUseCaseResponse(UserSettingSnapshotResponse):
    """Get user setting response."""


class GetUserSettingUseCase(BaseUseCase[GetUserSettingUseCaseRequest, GetUserSettingUseCaseResponse]):
    """Use case for getting user setting."""

    def __init__(
        self, uow: UnitOfWorkInterface, media_settings: MediaSettings, pending_retention_seconds: DurationSeconds
    ):
        """Initialize with unit of work and media settings."""
        self._uow = uow
        self._media = media_settings
        self._pending_retention_seconds = pending_retention_seconds

    async def execute(self, request: GetUserSettingUseCaseRequest) -> GetUserSettingUseCaseResponse:
        """Execute the get user setting use case."""
        async with self._uow:
            read_result = await self._uow.user_setting_query.get_by_user_id(request.user_id)

            # If no setting exists, return default setting
            if read_result is None:
                setting = UserSetting(user_id=request.user_id)
            else:
                setting = read_result.setting
            system_config = await self._uow.system_config.get()
            system_policy = (
                system_config.media_cleanup_policy if system_config is not None else SystemConfig().media_cleanup_policy
            )
            try:
                effective_media_cleanup_policy = derive_effective_media_cleanup_policy(
                    system_policy,
                    setting.media_cleanup.media_cleanup_policy,
                )
            except AppException:
                effective_media_cleanup_policy = system_policy
            await self._uow.commit()

            return build_user_setting_snapshot(
                GetUserSettingUseCaseResponse,
                setting=setting,
                media=self._media,
                pending_retention_seconds=self._pending_retention_seconds,
                system_policy=system_policy,
                effective_media_cleanup_policy=effective_media_cleanup_policy,
            )
