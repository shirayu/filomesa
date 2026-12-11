"""PostgreSQL advisory-lock coordination tests for the backend model lease contract."""

import asyncio

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.model_lease import ModelLeaseErrorKind
from filomesa.infrastructure.database.model_lease_coordination import SqlAlchemyModelLeaseCoordination


async def _hold_model_lock(
    session: AsyncSession,
    model: ModelIdentifier,
    entered: asyncio.Event,
    release: asyncio.Event,
) -> None:
    try:
        async with SqlAlchemyModelLeaseCoordination(session).lock(model):
            entered.set()
            await release.wait()
    finally:
        await session.rollback()


async def _enter_and_release_model_lock(
    session: AsyncSession,
    model: ModelIdentifier,
    entered: asyncio.Event,
) -> None:
    try:
        async with SqlAlchemyModelLeaseCoordination(session).lock(model):
            entered.set()
    finally:
        await session.rollback()


@pytest.mark.asyncio
async def test_model_lease_coordination_serializes_same_model_and_parallelizes_different_models(
    integration_database_url: str,
) -> None:
    engine = create_async_engine(integration_database_url, echo=False)
    first_session = AsyncSession(bind=engine, expire_on_commit=False)
    second_session = AsyncSession(bind=engine, expire_on_commit=False)
    third_session = AsyncSession(bind=engine, expire_on_commit=False)
    first_release = asyncio.Event()
    first_entered = asyncio.Event()
    second_entered = asyncio.Event()
    third_entered = asyncio.Event()
    same_model = ModelIdentifier.parse("provider/serial")
    different_model = ModelIdentifier.parse("provider/parallel")
    first_task: asyncio.Task[None] | None = None
    second_task: asyncio.Task[None] | None = None
    third_task: asyncio.Task[None] | None = None
    try:
        first_task = asyncio.create_task(_hold_model_lock(first_session, same_model, first_entered, first_release))
        await asyncio.wait_for(first_entered.wait(), timeout=1)
        second_task = asyncio.create_task(_enter_and_release_model_lock(second_session, same_model, second_entered))
        await asyncio.sleep(0)
        assert not second_entered.is_set()
        first_release.set()
        await asyncio.wait_for(asyncio.gather(first_task, second_task), timeout=2)

        first_release = asyncio.Event()
        first_entered.clear()
        second_entered.clear()
        third_entered.clear()
        first_task = asyncio.create_task(_hold_model_lock(first_session, same_model, first_entered, first_release))
        third_task = asyncio.create_task(_enter_and_release_model_lock(third_session, different_model, third_entered))
        await asyncio.wait_for(asyncio.gather(first_entered.wait(), third_entered.wait()), timeout=1)
        first_release.set()
        await asyncio.wait_for(asyncio.gather(first_task, third_task), timeout=2)
    finally:
        first_release.set()
        for task in (first_task, second_task, third_task):
            if task is not None and not task.done():
                task.cancel()
        await asyncio.gather(
            *(task for task in (first_task, second_task, third_task) if task is not None), return_exceptions=True
        )
        await first_session.close()
        await second_session.close()
        await third_session.close()
        await engine.dispose()


@pytest.mark.asyncio
async def test_model_lease_coordination_releases_after_holder_rollback(
    integration_database_url: str,
) -> None:
    engine = create_async_engine(integration_database_url, echo=False)
    holder_session = AsyncSession(bind=engine, expire_on_commit=False)
    waiter_session = AsyncSession(bind=engine, expire_on_commit=False)
    holder_entered = asyncio.Event()
    rollback_holder = asyncio.Event()
    waiter_entered = asyncio.Event()
    model = ModelIdentifier.parse("provider/crash-release")

    async def holder() -> None:
        try:
            async with SqlAlchemyModelLeaseCoordination(holder_session).lock(model):
                holder_entered.set()
                await rollback_holder.wait()
                await holder_session.rollback()
        finally:
            await holder_session.rollback()

    try:
        holder_task = asyncio.create_task(holder())
        await asyncio.wait_for(holder_entered.wait(), timeout=1)
        waiter_task = asyncio.create_task(_enter_and_release_model_lock(waiter_session, model, waiter_entered))
        await asyncio.sleep(0)
        assert not waiter_entered.is_set()
        rollback_holder.set()
        await asyncio.wait_for(asyncio.gather(holder_task, waiter_task), timeout=2)
        assert waiter_entered.is_set()
    finally:
        rollback_holder.set()
        await holder_session.close()
        await waiter_session.close()
        await engine.dispose()


@pytest.mark.asyncio
async def test_model_lease_coordination_maps_lock_timeout_to_closed_error(
    integration_database_url: str,
) -> None:
    engine = create_async_engine(integration_database_url, echo=False)
    holder_session = AsyncSession(bind=engine, expire_on_commit=False)
    waiter_session = AsyncSession(bind=engine, expire_on_commit=False)
    model = ModelIdentifier.parse("provider/timeout")
    lock = SqlAlchemyModelLeaseCoordination(holder_session).lock(model)
    try:
        await lock.__aenter__()
        with pytest.raises(AppException) as error:
            async with SqlAlchemyModelLeaseCoordination(waiter_session).lock(model):
                pass
        assert error.value.context["lease_error"] == ModelLeaseErrorKind.COORDINATION_TIMEOUT.value
    finally:
        await holder_session.rollback()
        await waiter_session.rollback()
        await holder_session.close()
        await waiter_session.close()
        await engine.dispose()
