"""Shared helpers for model lease scheduler integration tests."""

import asyncio
import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine
from sqlmodel import col

from filomesa.domain.errors.codes import ProviderErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.llm_provider import LLMProviderInterface
from filomesa.domain.services.model_lease_coordination import (
    ModelLeaseCoordinationInterface,
    ModelLeaseCoordinationLockInterface,
)
from filomesa.domain.services.provider_registry import ProviderRegistryInterface
from filomesa.domain.value_objects.chat_completion_result import ChatCompletionResult as ChatCompletion
from filomesa.domain.value_objects.chat_request import ChatCompletionRequest
from filomesa.domain.value_objects.identifiers import ProviderId, ProviderModelId, UserId
from filomesa.domain.value_objects.maintenance import MaintenanceJobContext
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.model_lease import ModelLeaseId, ModelLeaseProviderFailureState
from filomesa.domain.value_objects.model_status import ModelStatusSnapshot
from filomesa.domain.value_objects.provider_model import ProviderModel as Model
from filomesa.infrastructure.database.model_lease_models import ModelLeaseModel
from filomesa.infrastructure.database.models import User, UserRole
from filomesa.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
from filomesa.usecase.model_lease import (
    AcquireModelLeaseUseCase,
    AcquireModelLeaseUseCaseRequest,
    ListModelLeaseProviderFailuresUseCase,
    ListModelLeaseProviderFailuresUseCaseRequest,
)
from tests.factories.provider_registry import make_provider_registry
from tests.fakes.provider_streaming import ProviderStreamingNotImplemented


def job_context() -> MaintenanceJobContext:
    return MaintenanceJobContext(started_at=datetime.now(UTC), maintenance_run_token="run")


class RecordingProvider(ProviderStreamingNotImplemented):
    """LLMProviderInterface double exercising only model management for scheduler tests."""

    def __init__(self, *, fail: bool = False, fail_unload: bool = False) -> None:
        self._fail_unload = fail_unload
        self.load_calls: list[ProviderModelId] = []
        self.unload_calls: list[ProviderModelId] = []
        self._fail = fail

    @property
    def supports_model_management(self) -> bool:
        return True

    async def get_available_models(self) -> list[Model]:
        return [Model(id="model", created=0, object="model", owned_by="test")]

    async def complete_chat(self, request: ChatCompletionRequest) -> ChatCompletion:
        raise NotImplementedError

    def stream_model_status(self) -> AsyncGenerator[ModelStatusSnapshot]:
        raise NotImplementedError

    async def load_model(self, provider_model_id: ProviderModelId) -> None:
        if self._fail:
            raise AppException(ProviderErrorCode.MANAGEMENT_NOT_SUPPORTED, "load failed")
        self.load_calls.append(provider_model_id)

    async def unload_model(self, provider_model_id: ProviderModelId) -> None:
        if self._fail_unload:
            raise AppException(ProviderErrorCode.MANAGEMENT_NOT_SUPPORTED, "unload failed")
        self.unload_calls.append(provider_model_id)


def provider_registry_for(provider_id: ProviderId, provider: RecordingProvider) -> ProviderRegistryInterface:
    registry = make_provider_registry()
    fake_provider: LLMProviderInterface = provider
    registry.register(provider_id, fake_provider)
    return registry


async def create_committed_user(database_url: str) -> UserId:
    engine = create_async_engine(database_url, echo=False)
    user_id = uuid.uuid4()
    try:
        async with AsyncSession(bind=engine, expire_on_commit=False) as session:
            session.add(
                User(
                    id=user_id,
                    username=f"scheduler_user_{user_id.hex[:12]}",
                    email=f"scheduler_{user_id.hex[:12]}@example.com",
                    role=UserRole.USER,
                    is_active=True,
                )
            )
            await session.commit()
    finally:
        await engine.dispose()
    return user_id


def uow_for(engine: AsyncEngine) -> SqlAlchemyUnitOfWork:
    def session_factory() -> AsyncSession:
        return AsyncSession(bind=engine, expire_on_commit=False)

    return SqlAlchemyUnitOfWork(session_factory)


async def record_failure(engine: AsyncEngine, model: ModelIdentifier, state: ModelLeaseProviderFailureState) -> None:
    uow = uow_for(engine)
    async with uow:
        await uow.model_lease_provider_failure.set_failure(model_identifier=model, state=state)
        await uow.commit()


async def list_failure_states(engine: AsyncEngine) -> dict[str, ModelLeaseProviderFailureState]:
    response = await ListModelLeaseProviderFailuresUseCase(uow_for(engine)).execute(
        ListModelLeaseProviderFailuresUseCaseRequest()
    )
    return {failure.model_identifier.to_wire_value(): failure.state for failure in response.failures}


async def expire_lease(engine: AsyncEngine, lease_id: ModelLeaseId) -> None:
    async with AsyncSession(bind=engine, expire_on_commit=False) as session:
        await session.execute(
            update(ModelLeaseModel)
            .where(col(ModelLeaseModel.lease_id) == lease_id)
            .values(expires_at=datetime(2000, 1, 1, tzinfo=UTC))
        )
        await session.commit()


async def acquire_lease(engine: AsyncEngine, user_id: UserId, model: ModelIdentifier) -> ModelLeaseId:
    acquired = await AcquireModelLeaseUseCase(uow_for(engine)).execute(
        AcquireModelLeaseUseCaseRequest(
            user_id=user_id, model_identifier=model, owner_id=uuid.uuid4(), command_id=uuid.uuid4()
        )
    )
    return acquired.lease.lease_id


class _GatedLockScope:
    def __init__(
        self, inner: ModelLeaseCoordinationLockInterface, reached: asyncio.Event, proceed: asyncio.Event
    ) -> None:
        self._inner = inner
        self._reached = reached
        self._proceed = proceed

    async def __aenter__(self) -> ModelLeaseCoordinationLockInterface:
        self._reached.set()
        await self._proceed.wait()
        return await self._inner.__aenter__()

    async def __aexit__(self, exc_type: object, exc_value: object, traceback: object) -> None:
        await self._inner.__aexit__(exc_type, exc_value, traceback)


class _GatedCoordination:
    def __init__(self, inner: ModelLeaseCoordinationInterface, reached: asyncio.Event, proceed: asyncio.Event) -> None:
        self._inner = inner
        self._reached = reached
        self._proceed = proceed

    def lock(self, model_identifier: ModelIdentifier) -> ModelLeaseCoordinationLockInterface:
        return _GatedLockScope(self._inner.lock(model_identifier), self._reached, self._proceed)


class GatedUow(SqlAlchemyUnitOfWork):
    """Pause model locks so a test can interleave another UoW after candidate listing."""

    def __init__(self, engine: AsyncEngine, reached: asyncio.Event, proceed: asyncio.Event) -> None:
        super().__init__(lambda: AsyncSession(bind=engine, expire_on_commit=False))
        self._reached = reached
        self._proceed = proceed

    @property
    def model_lease_coordination(self) -> ModelLeaseCoordinationInterface:
        return _GatedCoordination(super().model_lease_coordination, self._reached, self._proceed)
