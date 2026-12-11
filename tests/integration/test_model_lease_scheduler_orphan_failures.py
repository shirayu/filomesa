"""Real-database coverage for orphaned keep-alive failure cleanup in the model lease scheduler."""

import asyncio

import pytest
from sqlalchemy.ext.asyncio import create_async_engine

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.model_lease import ModelLeaseId, ModelLeaseProviderFailureState
from filomesa.usecase.chat.load_model import LoadModelUseCase
from filomesa.usecase.chat.unload_model import UnloadModelUseCase, UnloadModelUseCaseRequest
from filomesa.usecase.maintenance.model_lease_keep_alive import ModelLeaseKeepAliveJob
from tests.integration.model_lease_scheduler_test_support import (
    GatedUow,
    RecordingProvider,
    acquire_lease,
    create_committed_user,
    expire_lease,
    job_context,
    list_failure_states,
    provider_registry_for,
    record_failure,
    uow_for,
)


@pytest.mark.asyncio
async def test_scheduler_tick_removes_keep_alive_failure_after_lease_expiry(integration_database_url: str) -> None:
    user_id = await create_committed_user(integration_database_url)
    model = ModelIdentifier.from_provider_model_id("scheduler-orphan", "model")
    engine = create_async_engine(integration_database_url, echo=False)
    try:
        lease_id = await acquire_lease(engine, user_id, model)
        await record_failure(engine, model, ModelLeaseProviderFailureState.KEEP_ALIVE_FAILED)
        await expire_lease(engine, lease_id)
        job = ModelLeaseKeepAliveJob(
            uow_factory=lambda: uow_for(engine),
            load_model_usecase=LoadModelUseCase(provider_registry_for("scheduler-orphan", RecordingProvider())),
        )

        result = await job.run(job_context())

        assert "scheduler-orphan/model" not in await list_failure_states(engine)
        assert result.error_count == 0
    finally:
        await engine.dispose()


@pytest.mark.asyncio
async def test_scheduler_tick_keeps_failure_rows_that_must_survive(integration_database_url: str) -> None:
    user_id = await create_committed_user(integration_database_url)
    leased = ModelIdentifier.from_provider_model_id("scheduler-keep-row", "leased")
    unload_failed = ModelIdentifier.from_provider_model_id("scheduler-keep-row", "unload")
    load_failed = ModelIdentifier.from_provider_model_id("scheduler-keep-row", "load")
    engine = create_async_engine(integration_database_url, echo=False)
    lease_id: ModelLeaseId | None = None
    try:
        lease_id = await acquire_lease(engine, user_id, leased)
        await record_failure(engine, unload_failed, ModelLeaseProviderFailureState.UNLOAD_FAILED)
        await record_failure(engine, load_failed, ModelLeaseProviderFailureState.LOAD_FAILED)
        job = ModelLeaseKeepAliveJob(
            uow_factory=lambda: uow_for(engine),
            load_model_usecase=LoadModelUseCase(
                provider_registry_for("scheduler-keep-row", RecordingProvider(fail=True))
            ),
        )

        await job.run(job_context())

        failures = await list_failure_states(engine)
        assert failures["scheduler-keep-row/leased"] is ModelLeaseProviderFailureState.KEEP_ALIVE_FAILED
        assert failures["scheduler-keep-row/unload"] is ModelLeaseProviderFailureState.UNLOAD_FAILED
        assert failures["scheduler-keep-row/load"] is ModelLeaseProviderFailureState.LOAD_FAILED
    finally:
        if lease_id is not None:
            await expire_lease(engine, lease_id)
        await engine.dispose()


@pytest.mark.asyncio
async def test_scheduler_cleanup_does_not_erase_unload_failure_committed_after_candidate_listing(
    integration_database_url: str,
) -> None:
    model = ModelIdentifier.from_provider_model_id("scheduler-race-unload", "model")
    engine = create_async_engine(integration_database_url, echo=False)
    reached, proceed = asyncio.Event(), asyncio.Event()
    try:
        await record_failure(engine, model, ModelLeaseProviderFailureState.KEEP_ALIVE_FAILED)
        job = ModelLeaseKeepAliveJob(
            uow_factory=lambda: GatedUow(engine, reached, proceed),
            load_model_usecase=LoadModelUseCase(provider_registry_for("scheduler-race-unload", RecordingProvider())),
        )
        task = asyncio.create_task(job.run(job_context()))
        await asyncio.wait_for(reached.wait(), timeout=5)

        with pytest.raises(AppException):
            await UnloadModelUseCase(
                uow=uow_for(engine),
                provider_registry=provider_registry_for("scheduler-race-unload", RecordingProvider(fail_unload=True)),
            ).execute(UnloadModelUseCaseRequest(model_identifier=model))
        proceed.set()
        await asyncio.wait_for(task, timeout=5)

        assert (await list_failure_states(engine))[
            "scheduler-race-unload/model"
        ] is ModelLeaseProviderFailureState.UNLOAD_FAILED
    finally:
        proceed.set()
        await engine.dispose()


@pytest.mark.asyncio
async def test_scheduler_cleanup_keeps_failure_when_lease_is_acquired_after_candidate_listing(
    integration_database_url: str,
) -> None:
    user_id = await create_committed_user(integration_database_url)
    model = ModelIdentifier.from_provider_model_id("scheduler-race-lease", "model")
    engine = create_async_engine(integration_database_url, echo=False)
    reached, proceed = asyncio.Event(), asyncio.Event()
    lease_id: ModelLeaseId | None = None
    try:
        await record_failure(engine, model, ModelLeaseProviderFailureState.KEEP_ALIVE_FAILED)
        job = ModelLeaseKeepAliveJob(
            uow_factory=lambda: GatedUow(engine, reached, proceed),
            load_model_usecase=LoadModelUseCase(
                provider_registry_for("scheduler-race-lease", RecordingProvider(fail=True))
            ),
        )
        task = asyncio.create_task(job.run(job_context()))
        await asyncio.wait_for(reached.wait(), timeout=5)
        lease_id = await acquire_lease(engine, user_id, model)
        proceed.set()
        await asyncio.wait_for(task, timeout=5)

        assert (await list_failure_states(engine))[
            "scheduler-race-lease/model"
        ] is ModelLeaseProviderFailureState.KEEP_ALIVE_FAILED
    finally:
        proceed.set()
        if lease_id is not None:
            await expire_lease(engine, lease_id)
        await engine.dispose()
