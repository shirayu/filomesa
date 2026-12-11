"""Real-database, production-UoW coverage for the backend model lease keep-alive scheduler."""

import asyncio
import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from filomesa.domain.value_objects.maintenance import MaintenanceJobStatus
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.infrastructure.database.model_lease_coordination import SqlAlchemyModelLeaseCoordination
from filomesa.infrastructure.database.repositories.model_lease import ModelLeaseRepositoryImpl
from filomesa.usecase.chat.load_model import LoadModelUseCase
from filomesa.usecase.chat.unload_model import UnloadModelUseCase, UnloadModelUseCaseRequest
from filomesa.usecase.maintenance.model_lease_keep_alive import ModelLeaseKeepAliveJob
from filomesa.usecase.model_lease import (
    AcquireModelLeaseUseCase,
    AcquireModelLeaseUseCaseRequest,
    ReleaseModelLeaseUseCase,
    ReleaseModelLeaseUseCaseRequest,
)
from tests.integration.model_lease_scheduler_test_support import (
    RecordingProvider,
    create_committed_user,
    job_context,
    provider_registry_for,
    uow_for,
)


async def _release(
    engine: AsyncEngine,
    *,
    lease_id: uuid.UUID,
    user_id: uuid.UUID,
    owner_id: uuid.UUID,
    model_identifier: ModelIdentifier,
) -> None:
    """Best-effort cleanup so leases do not leak into this session-scoped database's global scan."""
    await ReleaseModelLeaseUseCase(uow_for(engine)).execute(
        ReleaseModelLeaseUseCaseRequest(
            user_id=user_id,
            lease_id=lease_id,
            model_identifier=model_identifier,
            owner_id=owner_id,
        )
    )


@pytest.mark.asyncio
async def test_scheduler_keeps_alive_an_active_lease_through_production_uow(
    integration_database_url: str,
) -> None:
    """The scheduler uses DB-clock active leases and the shared coordination contract."""
    user_id = await create_committed_user(integration_database_url)
    model = ModelIdentifier.from_provider_model_id("scheduler-keep-alive", "model")
    owner_id = uuid.uuid4()
    engine = create_async_engine(integration_database_url, echo=False)
    provider = RecordingProvider()
    acquired = await AcquireModelLeaseUseCase(uow_for(engine)).execute(
        AcquireModelLeaseUseCaseRequest(
            user_id=user_id,
            model_identifier=model,
            owner_id=owner_id,
            command_id=uuid.uuid4(),
        )
    )
    try:
        job = ModelLeaseKeepAliveJob(
            uow_factory=lambda: uow_for(engine),
            load_model_usecase=LoadModelUseCase(provider_registry_for("scheduler-keep-alive", provider)),
        )
        result = await job.run(job_context())

        assert result.status == MaintenanceJobStatus.SUCCESS
        assert result.processed_count >= 1
        assert provider.load_calls == ["model"]
    finally:
        await _release(
            engine,
            lease_id=acquired.lease.lease_id,
            user_id=user_id,
            owner_id=owner_id,
            model_identifier=model,
        )
        await engine.dispose()


@pytest.mark.asyncio
async def test_scheduler_survives_restart_by_reading_db_clock_state(
    integration_database_url: str,
) -> None:
    """A fresh scheduler instance (simulating a backend restart) still keeps alive leases from before restart."""
    user_id = await create_committed_user(integration_database_url)
    model = ModelIdentifier.from_provider_model_id("scheduler-restart", "model")
    owner_id = uuid.uuid4()
    acquire_engine = create_async_engine(integration_database_url, echo=False)
    try:
        acquired = await AcquireModelLeaseUseCase(uow_for(acquire_engine)).execute(
            AcquireModelLeaseUseCaseRequest(
                user_id=user_id,
                model_identifier=model,
                owner_id=owner_id,
                command_id=uuid.uuid4(),
            )
        )
    finally:
        await acquire_engine.dispose()

    # Simulate a backend restart: a brand-new engine/UoW/job with no shared in-memory state.
    restarted_engine = create_async_engine(integration_database_url, echo=False)
    provider = RecordingProvider()
    try:
        job = ModelLeaseKeepAliveJob(
            uow_factory=lambda: uow_for(restarted_engine),
            load_model_usecase=LoadModelUseCase(provider_registry_for("scheduler-restart", provider)),
        )
        result = await job.run(job_context())

        assert result.processed_count >= 1
        assert provider.load_calls == ["model"]
    finally:
        await _release(
            restarted_engine,
            lease_id=acquired.lease.lease_id,
            user_id=user_id,
            owner_id=owner_id,
            model_identifier=model,
        )
        await restarted_engine.dispose()


@pytest.mark.asyncio
async def test_scheduler_ticks_from_competing_workers_are_duplicate_safe(
    integration_database_url: str,
) -> None:
    """Two scheduler workers ticking concurrently for the same model must serialize, not double/deadlock."""
    user_id = await create_committed_user(integration_database_url)
    model = ModelIdentifier.from_provider_model_id("scheduler-competing", "model")
    owner_id = uuid.uuid4()
    acquire_engine = create_async_engine(integration_database_url, echo=False)
    try:
        acquired = await AcquireModelLeaseUseCase(uow_for(acquire_engine)).execute(
            AcquireModelLeaseUseCaseRequest(
                user_id=user_id,
                model_identifier=model,
                owner_id=owner_id,
                command_id=uuid.uuid4(),
            )
        )
    finally:
        await acquire_engine.dispose()

    worker_engines = [create_async_engine(integration_database_url, echo=False) for _ in range(2)]
    providers = [RecordingProvider(), RecordingProvider()]
    try:
        jobs = [
            ModelLeaseKeepAliveJob(
                uow_factory=lambda engine=engine: uow_for(engine),
                load_model_usecase=LoadModelUseCase(provider_registry_for("scheduler-competing", provider)),
            )
            for engine, provider in zip(worker_engines, providers, strict=True)
        ]

        results = await asyncio.wait_for(asyncio.gather(*(job.run(job_context()) for job in jobs)), timeout=5)

        assert sum(result.processed_count for result in results) >= 2
        assert sum(len(provider.load_calls) for provider in providers) == 2
    finally:
        await _release(
            worker_engines[0],
            lease_id=acquired.lease.lease_id,
            user_id=user_id,
            owner_id=owner_id,
            model_identifier=model,
        )
        await asyncio.gather(*(engine.dispose() for engine in worker_engines))


@pytest.mark.asyncio
async def test_scheduler_keep_alive_waits_for_in_flight_unload_on_the_same_model(
    integration_database_url: str,
) -> None:
    """runtime-contract.json unload-before-scheduler: the scheduler must not race an in-flight unload."""
    user_id = await create_committed_user(integration_database_url)
    model = ModelIdentifier.from_provider_model_id("scheduler-vs-unload", "model")
    owner_id = uuid.uuid4()
    setup_engine = create_async_engine(integration_database_url, echo=False)
    try:
        acquired = await AcquireModelLeaseUseCase(uow_for(setup_engine)).execute(
            AcquireModelLeaseUseCaseRequest(
                user_id=user_id,
                model_identifier=model,
                owner_id=owner_id,
                command_id=uuid.uuid4(),
            )
        )
    finally:
        await setup_engine.dispose()

    unload_holder_engine = create_async_engine(integration_database_url, echo=False)
    unload_holder_session = AsyncSession(bind=unload_holder_engine, expire_on_commit=False)
    scheduler_engine = create_async_engine(integration_database_url, echo=False)
    holder_entered = asyncio.Event()
    release_holder = asyncio.Event()
    scheduler_provider = RecordingProvider()

    async def hold_unload_scope() -> None:
        try:
            async with SqlAlchemyModelLeaseCoordination(unload_holder_session).lock(model):
                holder_entered.set()
                await release_holder.wait()
        finally:
            await unload_holder_session.rollback()

    try:
        holder_task = asyncio.create_task(hold_unload_scope())
        await asyncio.wait_for(holder_entered.wait(), timeout=1)

        job = ModelLeaseKeepAliveJob(
            uow_factory=lambda: uow_for(scheduler_engine),
            load_model_usecase=LoadModelUseCase(provider_registry_for("scheduler-vs-unload", scheduler_provider)),
        )
        scheduler_task = asyncio.create_task(job.run(job_context()))
        await asyncio.sleep(0)
        assert scheduler_provider.load_calls == []

        release_holder.set()
        await asyncio.wait_for(holder_task, timeout=2)
        result = await asyncio.wait_for(scheduler_task, timeout=2)

        assert result.processed_count >= 1
        assert scheduler_provider.load_calls == ["model"]
    finally:
        release_holder.set()
        await unload_holder_session.close()
        await unload_holder_engine.dispose()
        await _release(
            scheduler_engine,
            lease_id=acquired.lease.lease_id,
            user_id=user_id,
            owner_id=owner_id,
            model_identifier=model,
        )
        await scheduler_engine.dispose()


@pytest.mark.asyncio
async def test_scheduler_skips_keep_alive_after_unload_clears_the_only_lease(
    integration_database_url: str,
) -> None:
    """runtime-contract.json unload-before-scheduler: keep-alive is skipped once no active lease remains."""
    user_id = await create_committed_user(integration_database_url)
    model = ModelIdentifier.from_provider_model_id("scheduler-after-unload", "model")
    owner_id = uuid.uuid4()
    engine = create_async_engine(integration_database_url, echo=False)
    unload_provider = RecordingProvider()
    scheduler_provider = RecordingProvider()
    try:
        acquired = await AcquireModelLeaseUseCase(uow_for(engine)).execute(
            AcquireModelLeaseUseCaseRequest(
                user_id=user_id,
                model_identifier=model,
                owner_id=owner_id,
                command_id=uuid.uuid4(),
            )
        )

        async with AsyncSession(bind=engine, expire_on_commit=False) as session:
            repository = ModelLeaseRepositoryImpl(session)
            deleted = await repository.release(
                lease_id=acquired.lease.lease_id,
                user_id=user_id,
                owner_id=owner_id,
                model_identifier=model,
            )
            await session.commit()
            assert deleted is True

        unload_result = await UnloadModelUseCase(
            uow=uow_for(engine), provider_registry=provider_registry_for("scheduler-after-unload", unload_provider)
        ).execute(UnloadModelUseCaseRequest(model_identifier=model))
        assert unload_result.blocked_by_active_lease is False
        assert unload_provider.unload_calls == ["model"]

        job = ModelLeaseKeepAliveJob(
            uow_factory=lambda: uow_for(engine),
            load_model_usecase=LoadModelUseCase(provider_registry_for("scheduler-after-unload", scheduler_provider)),
        )
        await job.run(job_context())

        assert scheduler_provider.load_calls == []
    finally:
        await engine.dispose()
