"""User setting repository implementation."""

from collections.abc import Sequence
from typing import Any, cast

from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from filomesa.domain.errors.codes import DatabaseErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.user_setting_command import (
    UserSettingCommandRepositoryInterface,
)
from filomesa.domain.repositories.user_setting_query import (
    UserSettingQueryRepositoryInterface,
    UserSettingReadResult,
)
from filomesa.domain.value_objects.identifiers import ProviderId, UserId
from filomesa.domain.value_objects.user_setting import UserSetting
from filomesa.infrastructure.database import models


def _migration_precondition_failed(user_id: UserId, error: ValidationError) -> AppException:
    return AppException(
        DatabaseErrorCode.MIGRATION_PRECONDITION_FAILED,
        f"Persisted settings for user_id={user_id} do not match the current grouped settings schema.",
        context={"user_id": str(user_id), "validation_error": str(error)},
    )


class UserSettingRepositoryImpl(
    UserSettingQueryRepositoryInterface,
    UserSettingCommandRepositoryInterface,
):
    """SQLModel implementation of user setting repository."""

    def __init__(self, session: AsyncSession):
        self._session = session

    async def get_by_user_id(self, user_id: UserId) -> UserSettingReadResult | None:
        """Get user setting by user ID."""
        statement = select(models.UserSetting).where(models.UserSetting.user_id == user_id)
        result = await self._session.execute(statement)
        db_setting = result.scalars().first()

        if db_setting is None:
            return None

        try:
            setting = UserSetting.model_validate_json(db_setting.settings_json)
        except ValidationError as e:
            raise _migration_precondition_failed(user_id, e) from e
        return UserSettingReadResult(setting=setting)

    async def get_by_user_ids(self, user_ids: Sequence[UserId]) -> dict[UserId, UserSettingReadResult]:
        """Load user settings in one database query for maintenance batches."""
        if not user_ids:
            return {}
        statement = select(models.UserSetting).where(cast(Any, models.UserSetting.user_id).in_(tuple(user_ids)))
        result = await self._session.execute(statement)
        settings: dict[UserId, UserSettingReadResult] = {}
        for db_setting in result.scalars().all():
            try:
                setting = UserSetting.model_validate_json(db_setting.settings_json)
            except ValidationError as e:
                raise _migration_precondition_failed(db_setting.user_id, e) from e
            settings[db_setting.user_id] = UserSettingReadResult(setting=setting)
        return settings

    async def create(self, setting: UserSetting) -> UserSetting:
        """Create a new user setting."""
        db_setting = models.UserSetting(
            user_id=setting.user_id,
            settings_json=setting.model_dump_json(),
        )
        self._session.add(db_setting)
        # NOTE: Commit responsibility moved to UseCase layer via UnitOfWork pattern

        return UserSetting.model_validate_json(db_setting.settings_json)

    async def update(self, setting: UserSetting) -> UserSetting:
        """Update user setting."""
        statement = select(models.UserSetting).where(models.UserSetting.user_id == setting.user_id)
        result = await self._session.execute(statement)
        db_setting = result.scalars().first()

        if db_setting is None:
            raise ValueError(f"User setting not found for user_id: {setting.user_id}")

        db_setting.settings_json = setting.model_dump_json()

        self._session.add(db_setting)
        # NOTE: Commit responsibility moved to UseCase layer via UnitOfWork pattern

        return UserSetting.model_validate_json(db_setting.settings_json)

    async def upsert(self, setting: UserSetting) -> UserSetting:
        """Create or update user setting."""
        existing = await self.get_by_user_id(setting.user_id)

        if existing is None:
            return await self.create(setting)
        else:
            return await self.update(setting)

    async def clear_default_model_for_provider(self, provider_id: ProviderId) -> None:
        """Clear every persisted selection owned by the provider."""
        statement = select(models.UserSetting)
        result = await self._session.execute(statement)
        db_settings = result.scalars().all()

        parsed: list[tuple[models.UserSetting, UserSetting]] = []
        for db_setting in db_settings:
            try:
                setting = UserSetting.model_validate_json(db_setting.settings_json)
            except ValidationError as e:
                raise _migration_precondition_failed(db_setting.user_id, e) from e
            parsed.append((db_setting, setting))

        prefix = f"{provider_id}/"
        for db_setting, setting in parsed:
            if setting.model_runtime.default_model is not None and setting.model_runtime.default_model.startswith(
                prefix
            ):
                updated_model_runtime = setting.model_runtime.model_copy(update={"default_model": None})
                updated_setting = setting.model_copy(update={"model_runtime": updated_model_runtime})
                db_setting.settings_json = updated_setting.model_dump_json()
                self._session.add(db_setting)
