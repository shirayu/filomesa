from __future__ import annotations

from pydantic import Field, TypeAdapter
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from filomesa.domain.repositories.system_config_repository import (
    SystemConfigRepositoryInterface,
)
from filomesa.domain.value_objects.system_config import ExportLimitSettings
from filomesa.domain.value_objects.system_config import SystemConfig as SystemConfigEntity
from filomesa.infrastructure.config.serialization import dump_json_with_secrets
from filomesa.infrastructure.database.models import SystemConfig


class _PersistedSystemConfig(SystemConfigEntity):
    """Require the migrated export region when validating stored config JSON."""

    export: ExportLimitSettings = Field(...)


class SystemConfigRepositoryImpl(SystemConfigRepositoryInterface):
    """Concrete implementation of SystemConfigRepositoryInterface using SQLAlchemy."""

    def __init__(self, db_session: AsyncSession):
        """Initialize with database session."""
        self._db = db_session

    async def get(self) -> SystemConfigEntity | None:
        """Get system configuration.

        Returns:
            SystemConfig if found, None otherwise
        """
        stmt = select(SystemConfig).where(SystemConfig.id == 1)
        result = await self._db.execute(stmt)
        config = result.scalar_one_or_none()

        if not config:
            return None

        return self._validate_persisted_config(config.config_json)

    @staticmethod
    def _validate_persisted_config(config_json: str) -> SystemConfigEntity:
        """Ignore removed attachment-only limits when loading stored settings."""
        payload = TypeAdapter(dict[str, object]).validate_json(config_json)
        media_payload = TypeAdapter(dict[str, object]).validate_python(payload.get("media", {}))
        media_payload.pop("text_attachment_total_max_bytes", None)
        media_payload.pop("text_attachment_max_bytes", None)
        media_payload.pop("text_attachment_max_count", None)
        payload["media"] = media_payload
        return _PersistedSystemConfig.model_validate(payload)

    async def upsert(self, config: SystemConfigEntity) -> SystemConfigEntity:
        """Create or update system configuration.

        Args:
            config: System configuration entity

        Returns:
            Updated system configuration
        """
        stmt = select(SystemConfig).where(SystemConfig.id == 1)
        result = await self._db.execute(stmt)
        db_config = result.scalar_one_or_none()

        if db_config:
            # Update existing configuration
            db_config.config_json = dump_json_with_secrets(config)
        else:
            # Create new configuration
            db_config = SystemConfig(
                id=1,
                config_json=dump_json_with_secrets(config),
            )
            self._db.add(db_config)

        # NOTE: Commit responsibility moved to UseCase layer via UnitOfWork pattern

        return self._validate_persisted_config(db_config.config_json)
