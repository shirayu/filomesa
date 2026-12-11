"""PostgreSQL production-UoW race tests for model lease release-all."""

import asyncio
import uuid
from collections.abc import Callable

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.infrastructure.database.model_lease_models import (
    ModelLeaseCommandModel,
    ModelLeaseControlModel,
    ModelLeaseModel,
)
from filomesa.infrastructure.database.models import User, UserRole
from filomesa.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
from filomesa.usecase.model_lease import (
    AcquireModelLeaseUseCase,
    AcquireModelLeaseUseCaseRequest,
    AcquireModelLeaseUseCaseResponse,
    ReleaseAllModelLeasesUseCase,
    ReleaseAllModelLeasesUseCaseRequest,
    ReleaseAllModelLeasesUseCaseResponse,
)


class _CommitGateUnitOfWork(SqlAlchemyUnitOfWork):
    """Pause the first production-UoW commit for an external visibility read."""

    def __init__(
        self,
        session_factory: Callable[[], AsyncSession],
        before_commit: asyncio.Event,
        allow_commit: asyncio.Event,
    ) -> None:
        super().__init__(session_factory)
        self._before_commit = before_commit
        self._allow_commit = allow_commit

    async def commit(self) -> None:
        self._before_commit.set()
        await self._allow_commit.wait()
        await super().commit()


async def _create_committed_user(database_url: str) -> uuid.UUID:
    engine = create_async_engine(database_url, echo=False)
    user_id = uuid.uuid4()
    try:
        async with AsyncSession(bind=engine, expire_on_commit=False) as session:
            session.add(
                User(
                    id=user_id,
                    username=f"lease_race_user_{user_id.hex[:12]}",
                    email=f"lease_race_{user_id.hex[:12]}@example.com",
                    role=UserRole.USER,
                    is_active=True,
                )
            )
            await session.commit()
    finally:
        await engine.dispose()
    return user_id


@pytest.mark.asyncio
async def test_acquire_and_release_all_are_serialized_by_production_uow(
    integration_database_url: str,
) -> None:
    """Concurrent commands expose only one serial order after both commits."""
    user_id = await _create_committed_user(integration_database_url)
    model = ModelIdentifier.parse("provider/release-all-race")
    engine = create_async_engine(integration_database_url, echo=False)

    def session_factory() -> AsyncSession:
        return AsyncSession(bind=engine, expire_on_commit=False)

    try:
        initial = await AcquireModelLeaseUseCase(SqlAlchemyUnitOfWork(session_factory)).execute(
            AcquireModelLeaseUseCaseRequest(
                user_id=user_id,
                model_identifier=model,
                owner_id=uuid.uuid4(),
                command_id=uuid.uuid4(),
            )
        )
        assert initial.lease.control_revision == 1

        start_barrier = asyncio.Barrier(2)
        before_commit = asyncio.Event()
        allow_commit = asyncio.Event()
        acquire_owner = uuid.uuid4()
        acquire_command = uuid.uuid4()

        def gated_uow() -> _CommitGateUnitOfWork:
            return _CommitGateUnitOfWork(session_factory, before_commit, allow_commit)

        async def acquire() -> object:
            await start_barrier.wait()
            return await AcquireModelLeaseUseCase(gated_uow()).execute(
                AcquireModelLeaseUseCaseRequest(
                    user_id=user_id,
                    model_identifier=model,
                    owner_id=acquire_owner,
                    command_id=acquire_command,
                    expected_control_revision=1,
                )
            )

        async def release_all() -> object:
            await start_barrier.wait()
            return await ReleaseAllModelLeasesUseCase(gated_uow()).execute(
                ReleaseAllModelLeasesUseCaseRequest(
                    user_id=user_id,
                    model_identifier=model,
                    expected_control_revision=1,
                )
            )

        async def run_race() -> tuple[object, object]:
            results = await asyncio.gather(acquire(), release_all(), return_exceptions=True)
            return results[0], results[1]

        race_task = asyncio.create_task(run_race())
        await asyncio.wait_for(before_commit.wait(), timeout=2)

        async with AsyncSession(bind=engine, expire_on_commit=False) as observer:
            visible_control = await observer.get(ModelLeaseControlModel, (user_id, model.to_wire_value()))
            assert visible_control is not None
            assert visible_control.control_revision == 1
            visible_leases = await observer.execute(
                select(ModelLeaseModel).where(
                    ModelLeaseModel.user_id == user_id,  # pyright: ignore[reportArgumentType]  # SQLModel class field typing
                    ModelLeaseModel.model_id == model.to_wire_value(),  # pyright: ignore[reportArgumentType]  # SQLModel class field typing
                )
            )
            assert [lease.lease_id for lease in visible_leases.scalars().all()] == [initial.lease.lease_id]

        allow_commit.set()
        acquire_result, release_result = await race_task

        assert isinstance(release_result, ReleaseAllModelLeasesUseCaseResponse)
        assert release_result.control.control_revision == 2
        if isinstance(acquire_result, AppException):
            assert acquire_result.error_code == ServerErrorCode.MODEL_LEASE_CONTROL_REVISION_CONFLICT
        else:
            assert isinstance(acquire_result, AcquireModelLeaseUseCaseResponse)
            assert acquire_result.lease.control_revision == 1

        async with AsyncSession(bind=engine, expire_on_commit=False) as session:
            control = await session.get(ModelLeaseControlModel, (user_id, model.to_wire_value()))
            assert control is not None
            assert control.control_revision == 2

            leases = await session.execute(
                select(ModelLeaseModel).where(
                    ModelLeaseModel.user_id == user_id,  # pyright: ignore[reportArgumentType]  # SQLModel class field typing
                    ModelLeaseModel.model_id == model.to_wire_value(),  # pyright: ignore[reportArgumentType]  # SQLModel class field typing
                )
            )
            assert leases.scalars().all() == []

            commands = await session.execute(
                select(ModelLeaseCommandModel).where(
                    ModelLeaseCommandModel.user_id == user_id,  # pyright: ignore[reportArgumentType]  # SQLModel class field typing
                    ModelLeaseCommandModel.model_id == model.to_wire_value(),  # pyright: ignore[reportArgumentType]  # SQLModel class field typing
                )
            )
            command_rows = commands.scalars().all()
            assert all(command.control_revision == 1 for command in command_rows)
            assert all(command.command_id != acquire_command for command in command_rows) == isinstance(
                acquire_result, AppException
            )
    finally:
        await engine.dispose()
