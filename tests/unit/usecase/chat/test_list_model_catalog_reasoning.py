"""Tests for reasoning summary selection in the model catalog."""

import uuid

import pytest

from filomesa.domain.value_objects.model_metadata import CapabilitySupport
from filomesa.usecase.chat.list_model_catalog import ListModelCatalogUseCase, ListModelCatalogUseCaseRequest
from tests.factories.provider_registry import make_provider_registry
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.chat.test_list_model_catalog import StubProvider, _model


@pytest.mark.asyncio
async def test_catalog_summary_uses_the_first_sorted_appearance_reasoning_support() -> None:
    first_wire_model = _model("shared").model_copy(
        update={
            "architecture": {"input_modalities": ["text"]},
            "meta": {"llamaswap": {"reasoning_supported": True, "reasoning": "on"}},
        }
    )
    second_wire_model = _model("shared").model_copy(
        update={
            "architecture": {"input_modalities": ["text"]},
            "meta": {"llamaswap": {"reasoning_supported": False, "reasoning": "off"}},
        }
    )
    registry = make_provider_registry()
    registry.register("z-provider", StubProvider(models=[first_wire_model]))
    registry.register("a-provider", StubProvider(models=[second_wire_model]))

    result = await ListModelCatalogUseCase(StubUnitOfWork(), registry).execute(
        ListModelCatalogUseCaseRequest(user_id=uuid.uuid4())
    )

    item = result.catalog.items[0]
    assert [appearance.wire_model_id for appearance in item.provider_appearances] == [
        "a-provider/shared",
        "z-provider/shared",
    ]
    assert item.capabilities.reasoning is CapabilitySupport.UNSUPPORTED
    assert not hasattr(item, "reasoning_mode")
