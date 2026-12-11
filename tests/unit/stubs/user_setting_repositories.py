"""Stub implementations for user setting repository interfaces."""

from collections.abc import Sequence

from filomesa.domain.repositories.user_setting_command import UserSettingCommandRepositoryInterface
from filomesa.domain.repositories.user_setting_query import (
    UserSettingQueryRepositoryInterface,
    UserSettingReadResult,
)
from filomesa.domain.value_objects.identifiers import ProviderId, UserId
from filomesa.domain.value_objects.user_setting import UserSetting


class StubUserSettingQueryRepository(UserSettingQueryRepositoryInterface):
    """Stub implementation of UserSettingQueryRepositoryInterface for testing."""

    def __init__(self) -> None:
        """Initialize with empty setting storage."""
        self._settings: dict[UserId, UserSetting] = {}

    async def get_by_user_id(self, user_id: UserId) -> UserSettingReadResult | None:
        """Get user setting by user ID."""
        setting = self._settings.get(user_id)
        if setting is None:
            return None
        return UserSettingReadResult(setting=setting)

    async def get_by_user_ids(self, user_ids: Sequence[UserId]) -> dict[UserId, UserSettingReadResult]:
        """Get a batch of user settings."""
        result: dict[UserId, UserSettingReadResult] = {}
        for user_id in user_ids:
            item = await self.get_by_user_id(user_id)
            if item is not None:
                result[user_id] = item
        return result


class StubUserSettingCommandRepository(UserSettingCommandRepositoryInterface):
    """Stub implementation of UserSettingCommandRepositoryInterface for testing."""

    def __init__(self, query_repo: StubUserSettingQueryRepository) -> None:
        """Initialize with reference to query repository for shared storage."""
        self._settings = query_repo._settings

    async def create(self, setting: UserSetting) -> UserSetting:
        """Create a new user setting."""
        self._settings[setting.user_id] = setting
        return setting

    async def update(self, setting: UserSetting) -> UserSetting:
        """Update user setting."""
        self._settings[setting.user_id] = setting
        return setting

    async def upsert(self, setting: UserSetting) -> UserSetting:
        """Create or update user setting."""
        self._settings[setting.user_id] = setting
        return setting

    async def clear_default_model_for_provider(self, provider_id: ProviderId) -> None:
        prefix = f"{provider_id}/"
        for user_id, setting in tuple(self._settings.items()):
            default_model = setting.model_runtime.default_model
            if default_model is not None and default_model.startswith(prefix):
                self._settings[user_id] = setting.model_copy(
                    update={"model_runtime": setting.model_runtime.model_copy(update={"default_model": None})}
                )
