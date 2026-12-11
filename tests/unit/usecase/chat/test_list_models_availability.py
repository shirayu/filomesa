"""Independent expected-value table for `ListModelsUseCaseResponse.availability`.

Each fixture below fixes a provider-registry observation (provider count,
per-provider error, per-provider models) and pairs it with an availability
value taken as a literal from the task contract, not derived from
`ListModelsUseCase._compute_availability`. This keeps the test an
independent oracle rather than a self-check against the implementation it
verifies.
"""

import uuid

import pytest

from filomesa.domain.errors.codes import ProviderErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.chat_service import ChatDomainService
from filomesa.domain.value_objects.model_availability import ModelAvailability
from filomesa.domain.value_objects.provider_model import ProviderModel as Model
from filomesa.infrastructure.providers.provider_registry import ProviderRegistry
from filomesa.usecase.chat.list_models import ListModelsUseCase, ListModelsUseCaseRequest
from tests.factories.provider_registry import make_provider_registry
from tests.unit.stubs.unit_of_work import StubUnitOfWork
from tests.unit.usecase.chat.test_list_models_with_provider_registry import StubProvider

USER_ID = uuid.uuid4()


def _request() -> ListModelsUseCaseRequest:
    return ListModelsUseCaseRequest(user_id=USER_ID)


def _model(model_id: str) -> Model:
    return Model(id=model_id, created=123456, object="model", owned_by="test")


def _usecase(chat_domain_service: ChatDomainService, registry: ProviderRegistry) -> ListModelsUseCase:
    return ListModelsUseCase(
        chat_domain_service=chat_domain_service,
        provider_registry=registry,
        unit_of_work=StubUnitOfWork(),
    )


@pytest.mark.asyncio
async def test_no_active_provider_is_no_active_provider(chat_domain_service: ChatDomainService) -> None:
    registry = make_provider_registry()

    result = await _usecase(chat_domain_service, registry).execute(_request())

    assert result.availability == ModelAvailability.NO_ACTIVE_PROVIDER
    assert result.models == []


@pytest.mark.asyncio
async def test_active_provider_with_empty_catalog_is_no_models(chat_domain_service: ChatDomainService) -> None:
    registry = make_provider_registry()
    registry.register("openai", StubProvider(models=[]))

    result = await _usecase(chat_domain_service, registry).execute(_request())

    assert result.availability == ModelAvailability.NO_MODELS
    assert result.models == []
    assert result.partial_errors is None


@pytest.mark.asyncio
async def test_partial_provider_failure_with_models_is_partial_failure(
    chat_domain_service: ChatDomainService,
) -> None:
    registry = make_provider_registry()
    registry.register("openai", StubProvider(models=[_model("gpt-4o")]))
    registry.register(
        "anthropic",
        StubProvider(error=AppException(ProviderErrorCode.PROVIDER_INACTIVE, "Provider is inactive")),
        is_active=True,
    )

    result = await _usecase(chat_domain_service, registry).execute(_request())

    assert result.availability == ModelAvailability.PARTIAL_FAILURE
    assert len(result.models) == 1
    assert result.partial_errors is not None


@pytest.mark.asyncio
async def test_partial_provider_failure_with_no_models_is_partial_failure(
    chat_domain_service: ChatDomainService,
) -> None:
    registry = make_provider_registry()
    registry.register(
        "anthropic",
        StubProvider(error=AppException(ProviderErrorCode.PROVIDER_INACTIVE, "Provider is inactive")),
        is_active=True,
    )

    result = await _usecase(chat_domain_service, registry).execute(_request())

    assert result.availability == ModelAvailability.PARTIAL_FAILURE
    assert result.models == []
    assert result.partial_errors is not None


@pytest.mark.asyncio
async def test_available_models_with_no_errors_is_available(chat_domain_service: ChatDomainService) -> None:
    registry = make_provider_registry()
    registry.register("openai", StubProvider(models=[_model("gpt-4o")]))

    result = await _usecase(chat_domain_service, registry).execute(_request())

    assert result.availability == ModelAvailability.AVAILABLE
    assert len(result.models) == 1
    assert result.partial_errors is None
