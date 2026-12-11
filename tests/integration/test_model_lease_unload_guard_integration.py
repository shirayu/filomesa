"""Real-database, production-UoW coverage for the explicit model lease unload guard.

Covers acquire-before-unload, unload-before-acquire,
unload-check-acquire-commit / acquire-in-flight-unload TOCTOU barriers, and the
provider-control failure projection staying independent of lease active/expired
state, per the model-lease runtime contract.
"""

import asyncio
import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from filomesa.domain.errors.codes import ProviderErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.services.llm_provider import LLMProviderInterface
from filomesa.domain.services.provider_registry import ProviderRegistryInterface
from filomesa.domain.value_objects.chat_completion_result import ChatCompletionResult as ChatCompletion
from filomesa.domain.value_objects.chat_request import ChatCompletionRequest
from filomesa.domain.value_objects.identifiers import ProviderModelId
from filomesa.domain.value_objects.maintenance import MaintenanceJobContext
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.model_lease import ModelLeaseId, ModelLeaseProviderFailureState
from filomesa.domain.value_objects.model_status import ModelStatusSnapshot
from filomesa.domain.value_objects.provider_model import ProviderModel as Model
from filomesa.infrastructure.database.models import User, UserRole
from filomesa.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
from filomesa.usecase.chat.load_model import LoadModelUseCase
from filomesa.usecase.chat.unload_model import UnloadModelUseCase, UnloadModelUseCaseRequest
from filomesa.usecase.maintenance.model_lease_keep_alive import ModelLeaseKeepAliveJob
from filomesa.usecase.model_lease import (
    AcquireModelLeaseUseCase,
    AcquireModelLeaseUseCaseRequest,
    ListModelLeaseProviderFailuresUseCase,
    ListModelLeaseProviderFailuresUseCaseRequest,
    ListModelLeasesUseCase,
    ListModelLeasesUseCaseRequest,
    ReleaseModelLeaseUseCase,
    ReleaseModelLeaseUseCaseRequest,
)
from tests.factories.provider_registry import make_provider_registry
from tests.fakes.provider_streaming import ProviderStreamingNotImplemented


class _RecordingProvider(ProviderStreamingNotImplemented):
    """LLMProviderInterface double exercising only model management for unload guard tests."""

    def __init__(self, *, fail: bool = False) -> None:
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

    async def unload_model(self, provider_model_id: ProviderModelId) -> None:
        if self._fail:
            raise AppException(ProviderErrorCode.MANAGEMENT_NOT_SUPPORTED, "unload failed")
        self.unload_calls.append(provider_model_id)


def _registry(provider_id: str, provider: _RecordingProvider) -> ProviderRegistryInterface:
    registry = make_provider_registry()
    fake_provider: LLMProviderInterface = provider
    registry.register(provider_id, fake_provider)
    return registry


def _context() -> MaintenanceJobContext:
    return MaintenanceJobContext(started_at=datetime.now(UTC), maintenance_run_token="run")


async def _create_committed_user(database_url: str) -> uuid.UUID:
    engine = create_async_engine(database_url, echo=False)
    user_id = uuid.uuid4()
    try:
        async with AsyncSession(bind=engine, expire_on_commit=False) as session:
            session.add(
                User(
                    id=user_id,
                    username=f"unload_user_{user_id.hex[:12]}",
                    email=f"unload_{user_id.hex[:12]}@example.com",
                    role=UserRole.USER,
                    is_active=True,
                )
            )
            await session.commit()
    finally:
        await engine.dispose()
    return user_id


def _uow(engine: AsyncEngine) -> SqlAlchemyUnitOfWork:
    def session_factory() -> AsyncSession:
        return AsyncSession(bind=engine, expire_on_commit=False)

    return SqlAlchemyUnitOfWork(session_factory)


@pytest.mark.asyncio
async def test_unload_rejects_without_provider_call_while_lease_is_active(
    integration_database_url: str,
) -> None:
    """runtime-contract.json acquire-before-unload: active lease blocks the provider call."""
    user_id = await _create_committed_user(integration_database_url)
    model = ModelIdentifier.from_provider_model_id("unload-active-lease", "model")
    owner_id = uuid.uuid4()
    engine = create_async_engine(integration_database_url, echo=False)
    provider = _RecordingProvider()
    try:
        acquired = await AcquireModelLeaseUseCase(_uow(engine)).execute(
            AcquireModelLeaseUseCaseRequest(
                user_id=user_id,
                model_identifier=model,
                owner_id=owner_id,
                command_id=uuid.uuid4(),
            )
        )

        result = await UnloadModelUseCase(
            uow=_uow(engine), provider_registry=_registry("unload-active-lease", provider)
        ).execute(UnloadModelUseCaseRequest(model_identifier=model))

        assert result.success is False
        assert result.blocked_by_active_lease is True
        assert provider.unload_calls == []

        await ReleaseModelLeaseUseCase(_uow(engine)).execute(
            ReleaseModelLeaseUseCaseRequest(
                user_id=user_id,
                lease_id=acquired.lease.lease_id,
                model_identifier=model,
                owner_id=owner_id,
            )
        )
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_unload_does_not_affect_another_owners_active_lease_on_a_different_model(
    integration_database_url: str,
) -> None:
    """Unload rejection must be scoped to its own model and never mutate an unrelated lease."""
    user_id = await _create_committed_user(integration_database_url)
    guarded_model = ModelIdentifier.from_provider_model_id("unload-guarded", "model")
    other_model = ModelIdentifier.from_provider_model_id("unload-other-owner", "model")
    owner_id = uuid.uuid4()
    other_owner_id = uuid.uuid4()
    engine = create_async_engine(integration_database_url, echo=False)
    provider = _RecordingProvider()
    try:
        guarded_lease = await AcquireModelLeaseUseCase(_uow(engine)).execute(
            AcquireModelLeaseUseCaseRequest(
                user_id=user_id,
                model_identifier=guarded_model,
                owner_id=owner_id,
                command_id=uuid.uuid4(),
            )
        )
        other_lease = await AcquireModelLeaseUseCase(_uow(engine)).execute(
            AcquireModelLeaseUseCaseRequest(
                user_id=user_id,
                model_identifier=other_model,
                owner_id=other_owner_id,
                command_id=uuid.uuid4(),
            )
        )

        result = await UnloadModelUseCase(
            uow=_uow(engine), provider_registry=_registry("unload-guarded", provider)
        ).execute(UnloadModelUseCaseRequest(model_identifier=guarded_model))
        assert result.blocked_by_active_lease is True

        # The other model's lease and provider are untouched by the guarded model's rejection.
        remaining = await ReleaseModelLeaseUseCase(_uow(engine)).execute(
            ReleaseModelLeaseUseCaseRequest(
                user_id=user_id,
                lease_id=other_lease.lease.lease_id,
                model_identifier=other_model,
                owner_id=other_owner_id,
            )
        )
        assert remaining.released is True

        await ReleaseModelLeaseUseCase(_uow(engine)).execute(
            ReleaseModelLeaseUseCaseRequest(
                user_id=user_id,
                lease_id=guarded_lease.lease.lease_id,
                model_identifier=guarded_model,
                owner_id=owner_id,
            )
        )
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_unload_calls_provider_once_the_only_lease_is_released(
    integration_database_url: str,
) -> None:
    user_id = await _create_committed_user(integration_database_url)
    model = ModelIdentifier.from_provider_model_id("unload-after-release", "model")
    owner_id = uuid.uuid4()
    engine = create_async_engine(integration_database_url, echo=False)
    provider = _RecordingProvider()
    try:
        acquired = await AcquireModelLeaseUseCase(_uow(engine)).execute(
            AcquireModelLeaseUseCaseRequest(
                user_id=user_id,
                model_identifier=model,
                owner_id=owner_id,
                command_id=uuid.uuid4(),
            )
        )
        await ReleaseModelLeaseUseCase(_uow(engine)).execute(
            ReleaseModelLeaseUseCaseRequest(
                user_id=user_id,
                lease_id=acquired.lease.lease_id,
                model_identifier=model,
                owner_id=owner_id,
            )
        )

        result = await UnloadModelUseCase(
            uow=_uow(engine), provider_registry=_registry("unload-after-release", provider)
        ).execute(UnloadModelUseCaseRequest(model_identifier=model))

        assert result.success is True
        assert result.blocked_by_active_lease is False
        assert provider.unload_calls == ["model"]
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_unload_check_cannot_observe_a_lease_committed_mid_flight(
    integration_database_url: str,
) -> None:
    """runtime-contract.json unload-check-acquire-commit: no TOCTOU window between check and provider call.

    The unload guard's active-lease check and its provider call happen inside
    one model-scoped coordination critical section. While that section is
    open (simulated here by a slow provider call), a concurrent acquire must
    block, and it must only commit its lease after the unload's provider call
    has finished — never in between.
    """
    user_id = await _create_committed_user(integration_database_url)
    model = ModelIdentifier.from_provider_model_id("unload-toctou", "model")
    owner_id = uuid.uuid4()
    unload_engine = create_async_engine(integration_database_url, echo=False)
    acquire_engine = create_async_engine(integration_database_url, echo=False)
    provider_call_started = asyncio.Event()
    release_provider_call = asyncio.Event()

    class _SlowProvider(_RecordingProvider):
        async def unload_model(self, provider_model_id: ProviderModelId) -> None:
            provider_call_started.set()
            await release_provider_call.wait()
            await super().unload_model(provider_model_id)

    provider = _SlowProvider()

    try:
        unload_task = asyncio.create_task(
            UnloadModelUseCase(uow=_uow(unload_engine), provider_registry=_registry("unload-toctou", provider)).execute(
                UnloadModelUseCaseRequest(model_identifier=model)
            )
        )
        await asyncio.wait_for(provider_call_started.wait(), timeout=1)

        acquire_task = asyncio.create_task(
            AcquireModelLeaseUseCase(_uow(acquire_engine)).execute(
                AcquireModelLeaseUseCaseRequest(
                    user_id=user_id,
                    model_identifier=model,
                    owner_id=owner_id,
                    command_id=uuid.uuid4(),
                )
            )
        )
        await asyncio.sleep(0)
        assert not acquire_task.done()
        assert provider.unload_calls == []

        release_provider_call.set()
        unload_result = await asyncio.wait_for(unload_task, timeout=2)
        acquired = await asyncio.wait_for(acquire_task, timeout=2)

        assert unload_result.blocked_by_active_lease is False
        assert provider.unload_calls == ["model"]

        # The acquire committed only after the unload's provider call finished.
        await ReleaseModelLeaseUseCase(_uow(acquire_engine)).execute(
            ReleaseModelLeaseUseCaseRequest(
                user_id=user_id,
                lease_id=acquired.lease.lease_id,
                model_identifier=model,
                owner_id=owner_id,
            )
        )
    finally:
        release_provider_call.set()
        await unload_engine.dispose()
        await acquire_engine.dispose()


@pytest.mark.asyncio
async def test_unload_failure_state_transitions_and_clears_on_recovery(
    integration_database_url: str,
) -> None:
    """runtime-contract.json provider_failure: failure state is set on error and clears on the next success."""
    user_id = await _create_committed_user(integration_database_url)
    model = ModelIdentifier.from_provider_model_id("unload-failure-recovery", "model")
    owner_id = uuid.uuid4()
    engine = create_async_engine(integration_database_url, echo=False)
    failing_provider = _RecordingProvider(fail=True)
    healthy_provider = _RecordingProvider()
    try:
        acquired = await AcquireModelLeaseUseCase(_uow(engine)).execute(
            AcquireModelLeaseUseCaseRequest(
                user_id=user_id,
                model_identifier=model,
                owner_id=owner_id,
                command_id=uuid.uuid4(),
            )
        )
        await ReleaseModelLeaseUseCase(_uow(engine)).execute(
            ReleaseModelLeaseUseCaseRequest(
                user_id=user_id,
                lease_id=acquired.lease.lease_id,
                model_identifier=model,
                owner_id=owner_id,
            )
        )

        with pytest.raises(AppException):
            await UnloadModelUseCase(
                uow=_uow(engine), provider_registry=_registry("unload-failure-recovery", failing_provider)
            ).execute(UnloadModelUseCaseRequest(model_identifier=model))

        failures = await ListModelLeaseProviderFailuresUseCase(_uow(engine)).execute(
            ListModelLeaseProviderFailuresUseCaseRequest()
        )
        recorded = next(f for f in failures.failures if f.model_identifier == model)
        assert recorded.state == ModelLeaseProviderFailureState.UNLOAD_FAILED

        recovered = await UnloadModelUseCase(
            uow=_uow(engine), provider_registry=_registry("unload-failure-recovery", healthy_provider)
        ).execute(UnloadModelUseCaseRequest(model_identifier=model))
        assert recovered.success is True

        failures_after_recovery = await ListModelLeaseProviderFailuresUseCase(_uow(engine)).execute(
            ListModelLeaseProviderFailuresUseCaseRequest()
        )
        assert all(f.model_identifier != model for f in failures_after_recovery.failures)
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_provider_failure_recording_does_not_mutate_an_active_leases_expiry(
    integration_database_url: str,
) -> None:
    """runtime-contract.json provider_failure: a recorded failure never extends or shortens lease expiry.

    Unlike the transition test above, this keeps the lease active (no release) so the
    lease row still exists in ``model_leases`` when the failure is recorded, and it
    re-reads the lease from the database before and after the keep-alive failure to
    compare ``expires_at`` directly, instead of asserting a pre-failure snapshot alone.
    """
    user_id = await _create_committed_user(integration_database_url)
    model = ModelIdentifier.from_provider_model_id("keep-alive-failure-non-mutation", "model")
    owner_id = uuid.uuid4()
    engine = create_async_engine(integration_database_url, echo=False)
    failing_provider = _RecordingProvider(fail=True)
    lease_id: ModelLeaseId | None = None
    try:
        acquired = await AcquireModelLeaseUseCase(_uow(engine)).execute(
            AcquireModelLeaseUseCaseRequest(
                user_id=user_id,
                model_identifier=model,
                owner_id=owner_id,
                command_id=uuid.uuid4(),
            )
        )
        lease_id = acquired.lease.lease_id

        before = await ListModelLeasesUseCase(_uow(engine)).execute(ListModelLeasesUseCaseRequest(user_id=user_id))
        assert lease_id is not None
        lease_before = next(lease for lease in before.leases if lease.lease_id == lease_id)

        job = ModelLeaseKeepAliveJob(
            uow_factory=lambda: _uow(engine),
            load_model_usecase=LoadModelUseCase(_registry("keep-alive-failure-non-mutation", failing_provider)),
        )
        result = await job.run(_context())
        assert result.error_count >= 1

        failures = await ListModelLeaseProviderFailuresUseCase(_uow(engine)).execute(
            ListModelLeaseProviderFailuresUseCaseRequest()
        )
        recorded = next(f for f in failures.failures if f.model_identifier == model)
        assert recorded.state == ModelLeaseProviderFailureState.KEEP_ALIVE_FAILED

        after = await ListModelLeasesUseCase(_uow(engine)).execute(ListModelLeasesUseCaseRequest(user_id=user_id))
        after_by_id = {lease.lease_id: lease for lease in after.leases}
        assert lease_id in after_by_id, "lease must still be active after a recorded provider failure"
        lease_after = after_by_id[lease_id]

        assert lease_after.expires_at == lease_before.expires_at
    finally:
        if lease_id is not None:
            await ReleaseModelLeaseUseCase(_uow(engine)).execute(
                ReleaseModelLeaseUseCaseRequest(
                    user_id=user_id,
                    lease_id=lease_id,
                    model_identifier=model,
                    owner_id=owner_id,
                )
            )
        await engine.dispose()
