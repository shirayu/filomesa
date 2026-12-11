"""Unit of Work wiring for user setting repositories."""

from typing import Any, cast

from filomesa.domain.repositories.user_setting_command import UserSettingCommandRepositoryInterface
from filomesa.domain.repositories.user_setting_query import UserSettingQueryRepositoryInterface
from filomesa.infrastructure.database.unit_of_work_active_repositories import ActiveRepositories


class UserSettingRepositoryAccessMixin:
    """Expose the shared user setting query and command repositories."""

    @property
    def user_setting(self) -> UserSettingQueryRepositoryInterface:
        return cast(ActiveRepositories, cast(Any, self)._repos).user_setting

    @property
    def user_setting_query(self) -> UserSettingQueryRepositoryInterface:
        return cast(ActiveRepositories, cast(Any, self)._repos).user_setting

    @property
    def user_setting_command(self) -> UserSettingCommandRepositoryInterface:
        return cast(ActiveRepositories, cast(Any, self)._repos).user_setting


__all__ = ["UserSettingRepositoryAccessMixin"]
