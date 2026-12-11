"""SQLAlchemy repository for the parsed LiteLLM catalog cache."""

from __future__ import annotations

import json

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from filomesa.domain.repositories.litellm_catalog_cache_repository import (
    LiteLLMCatalogCacheRecord,
    LiteLLMCatalogCacheRepositoryInterface,
)
from filomesa.domain.value_objects.model_metadata import LiteLLMCapabilitySignals
from filomesa.infrastructure.database.litellm_catalog_models import LiteLLMCatalogCacheModel


class _PersistedCatalogPayload(BaseModel):
    """Current ``catalog_json`` shape: token and capability maps under named keys."""

    model_config = ConfigDict(extra="ignore")

    catalog: dict[str, int]
    capabilities: dict[str, LiteLLMCapabilitySignals] = Field(default_factory=dict)


_PAYLOAD_ADAPTER: TypeAdapter[_PersistedCatalogPayload] = TypeAdapter(_PersistedCatalogPayload)


def _decode_catalog_json(raw_json: str) -> tuple[dict[str, int], dict[str, LiteLLMCapabilitySignals]]:
    """Decode the current wrapped catalog payload."""
    payload = _PAYLOAD_ADAPTER.validate_json(raw_json)
    return payload.catalog, payload.capabilities


def _encode_catalog_json(record: LiteLLMCatalogCacheRecord) -> str:
    payload = {
        "catalog": dict(record.catalog),
        "capabilities": {key: signals.model_dump(exclude_none=True) for key, signals in record.capabilities.items()},
    }
    return json.dumps(payload, separators=(",", ":"), sort_keys=True)


class LiteLLMCatalogCacheRepositoryImpl(LiteLLMCatalogCacheRepositoryInterface):
    """Persist the parsed catalog through the active Unit of Work session."""

    def __init__(self, db_session: AsyncSession):
        self._db = db_session

    async def get(self) -> LiteLLMCatalogCacheRecord | None:
        result = await self._db.execute(select(LiteLLMCatalogCacheModel).where(LiteLLMCatalogCacheModel.id == 1))
        row = result.scalar_one_or_none()
        if row is None:
            return None
        catalog, capabilities = _decode_catalog_json(row.catalog_json)
        return LiteLLMCatalogCacheRecord(
            catalog=catalog, capabilities=capabilities, fetched_at=row.fetched_at, fetch_url=row.fetch_url
        )

    async def upsert(self, record: LiteLLMCatalogCacheRecord) -> LiteLLMCatalogCacheRecord:
        row = await self._db.get(LiteLLMCatalogCacheModel, 1)
        catalog_json = _encode_catalog_json(record)
        if row is None:
            row = LiteLLMCatalogCacheModel(id=1, catalog_json=catalog_json, fetched_at=record.fetched_at)
            self._db.add(row)
        else:
            row.catalog_json = catalog_json
            row.fetched_at = record.fetched_at
        row.fetch_url = record.fetch_url
        return record


__all__ = ["LiteLLMCatalogCacheRepositoryImpl"]
