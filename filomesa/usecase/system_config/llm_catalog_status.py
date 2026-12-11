"""Use case for reading the persisted LiteLLM catalog cache status."""

from __future__ import annotations

from datetime import datetime

from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse


class GetLlmCatalogStatusUseCaseRequest(UseCaseRequest):
    """Request for the current catalog cache status."""


class GetLlmCatalogStatusUseCaseResponse(UseCaseResponse):
    """Status of the persisted catalog cache, if a fetch has ever succeeded."""

    fetched_at: datetime | None
    fetch_url: str | None
    model_count: int


class GetLlmCatalogStatusUseCase(
    BaseUseCase[GetLlmCatalogStatusUseCaseRequest, GetLlmCatalogStatusUseCaseResponse],
):
    """Read the persisted catalog cache without triggering a fetch."""

    def __init__(self, unit_of_work: UnitOfWorkInterface):
        self._uow = unit_of_work

    async def execute(self, request: GetLlmCatalogStatusUseCaseRequest) -> GetLlmCatalogStatusUseCaseResponse:
        del request
        async with self._uow:
            record = await self._uow.litellm_catalog_cache.get()
            await self._uow.commit()
        if record is None:
            return GetLlmCatalogStatusUseCaseResponse(fetched_at=None, fetch_url=None, model_count=0)
        return GetLlmCatalogStatusUseCaseResponse(
            fetched_at=record.fetched_at,
            fetch_url=record.fetch_url,
            model_count=len(record.catalog),
        )
