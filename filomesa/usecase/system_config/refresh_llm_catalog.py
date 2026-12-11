"""Use case for an administrator-triggered LiteLLM catalog refresh."""

from __future__ import annotations

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.litellm_context_catalog import LiteLLMContextCatalogAdmin
from filomesa.usecase.common.base import BaseUseCase
from filomesa.usecase.common.types import UseCaseRequest, UseCaseResponse


class RefreshLlmCatalogUseCaseRequest(UseCaseRequest):
    """Request for an immediate catalog refresh."""


class RefreshLlmCatalogUseCaseResponse(UseCaseResponse):
    """Outcome of an immediate catalog refresh."""

    refreshed: bool
    model_count: int


class RefreshLlmCatalogUseCase(
    BaseUseCase[RefreshLlmCatalogUseCaseRequest, RefreshLlmCatalogUseCaseResponse],
):
    """Fetch and persist the catalog while keeping transaction ownership here."""

    def __init__(self, unit_of_work: UnitOfWorkInterface, catalog: LiteLLMContextCatalogAdmin):
        self._uow = unit_of_work
        self._catalog = catalog

    async def execute(self, request: RefreshLlmCatalogUseCaseRequest) -> RefreshLlmCatalogUseCaseResponse:
        del request
        record = await self._catalog.refresh()
        if record is None:
            return RefreshLlmCatalogUseCaseResponse(refreshed=False, model_count=0)
        try:
            async with self._uow:
                await self._uow.litellm_catalog_cache.upsert(record)
                await self._uow.commit()
        except Exception as exc:  # noqa: BLE001 - expose durable refresh failure to the admin caller
            raise AppException(ServerErrorCode.INTERNAL_ERROR, "failed to persist LiteLLM catalog refresh") from exc
        self._catalog.mark_persistence_saved(record)
        return RefreshLlmCatalogUseCaseResponse(refreshed=True, model_count=len(record.catalog))
