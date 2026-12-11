"""Provider configuration repository implementation."""

from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import asc, select

from filomesa.domain.entities.provider_config import ProviderConfig
from filomesa.domain.repositories.provider_config_command import (
    ProviderConfigCommandRepositoryInterface,
)
from filomesa.domain.repositories.provider_config_query import (
    ProviderConfigQueryRepositoryInterface,
)
from filomesa.domain.value_objects.identifiers import ProviderId
from filomesa.infrastructure.database import models


class ProviderConfigRepositoryImpl(
    ProviderConfigQueryRepositoryInterface,
    ProviderConfigCommandRepositoryInterface,
):
    """SQLModel implementation of provider configuration repository."""

    def __init__(self, session: AsyncSession):
        self._session = session

    @staticmethod
    def _to_entity(db_config: models.ProviderConfig) -> ProviderConfig:
        return ProviderConfig.model_validate(db_config, from_attributes=True)

    async def get_by_id(self, provider_id: ProviderId) -> ProviderConfig | None:
        statement = select(models.ProviderConfig).where(models.ProviderConfig.id == provider_id)
        result = await self._session.execute(statement)
        db_config = result.scalars().first()
        if db_config is None:
            return None
        return self._to_entity(db_config)

    async def list_all(self) -> list[ProviderConfig]:
        statement = select(models.ProviderConfig).order_by(asc(models.ProviderConfig.created_at))
        result = await self._session.execute(statement)
        return [self._to_entity(config) for config in result.scalars().all()]

    async def list_active(self) -> list[ProviderConfig]:
        statement = (
            select(models.ProviderConfig)
            .where(models.ProviderConfig.is_active)
            .order_by(asc(models.ProviderConfig.created_at))
        )
        result = await self._session.execute(statement)
        return [self._to_entity(config) for config in result.scalars().all()]

    async def get_api_key(self, provider_id: ProviderId) -> str | None:
        statement = select(models.ProviderConfig.api_key).where(models.ProviderConfig.id == provider_id)
        result = await self._session.execute(statement)
        return result.scalars().first()

    async def create(self, config: ProviderConfig, api_key: str | None) -> ProviderConfig:
        now = datetime.now(UTC)
        db_config = models.ProviderConfig(
            id=config.id,
            name=config.name,
            provider_type=config.provider_type,
            base_url=config.base_url,
            api_key=api_key,
            timeout_seconds=config.timeout_seconds,
            model_management_url=config.model_management_url,
            stream_first_token_timeout_seconds=config.stream_first_token_timeout_seconds,
            stream_inter_chunk_timeout_seconds=config.stream_inter_chunk_timeout_seconds,
            stream_model_load_timeout_seconds=config.stream_model_load_timeout_seconds,
            is_active=config.is_active,
            created_at=config.created_at or now,
            updated_at=config.updated_at or now,
        )
        self._session.add(db_config)
        return self._to_entity(db_config)

    async def update(
        self,
        config: ProviderConfig,
        api_key: str | None,
        *,
        update_api_key: bool = False,
    ) -> ProviderConfig:
        statement = select(models.ProviderConfig).where(models.ProviderConfig.id == config.id)
        result = await self._session.execute(statement)
        db_config = result.scalars().first()
        if db_config is None:
            raise ValueError(f"Provider config not found: {config.id}")

        db_config.name = config.name
        db_config.provider_type = config.provider_type
        db_config.base_url = config.base_url
        db_config.timeout_seconds = config.timeout_seconds
        db_config.model_management_url = config.model_management_url
        db_config.stream_first_token_timeout_seconds = config.stream_first_token_timeout_seconds
        db_config.stream_inter_chunk_timeout_seconds = config.stream_inter_chunk_timeout_seconds
        db_config.stream_model_load_timeout_seconds = config.stream_model_load_timeout_seconds
        db_config.is_active = config.is_active
        if update_api_key:
            db_config.api_key = api_key
        db_config.updated_at = datetime.now(UTC)

        self._session.add(db_config)
        return self._to_entity(db_config)

    async def delete(self, provider_id: ProviderId) -> None:
        statement = select(models.ProviderConfig).where(models.ProviderConfig.id == provider_id)
        result = await self._session.execute(statement)
        db_config = result.scalars().first()
        if db_config is None:
            raise ValueError(f"Provider config not found: {provider_id}")
        await self._session.delete(db_config)
