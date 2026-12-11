"""Model lease use case tests wired through the production unit of work."""

import asyncio
import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.infrastructure.database.repositories.model_lease import ModelLeaseRepositoryImpl
from filomesa.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork
from filomesa.usecase.model_lease import (
    AcquireModelLeaseUseCase,
    AcquireModelLeaseUseCaseRequest,
    ReleaseModelLeaseUseCase,
    ReleaseModelLeaseUseCaseRequest,
    RenewModelLeaseUseCase,
    RenewModelLeaseUseCaseRequest,
)
from tests.integration.model_lease_support import create_committed_user


@pytest.mark.asyncio
async def test_model_lease_usecase_acquires_concurrently_through_production_uow(
    integration_database_url: str,
) -> None:
    """Acquire/reacquire critical section, production UoW wiring."""
    user_id = await create_committed_user(integration_database_url)
    model = ModelIdentifier.parse("provider/concurrent")
    owner_ids = (uuid.uuid4(), uuid.uuid4())
    engines = [create_async_engine(integration_database_url, echo=False) for _ in owner_ids]
    acquired_leases: list[tuple[uuid.UUID, uuid.UUID]] = []

    async def acquire(engine: AsyncEngine, owner_id: uuid.UUID):
        def session_factory() -> AsyncSession:
            return AsyncSession(bind=engine, expire_on_commit=False)

        response = await AcquireModelLeaseUseCase(SqlAlchemyUnitOfWork(session_factory)).execute(
            AcquireModelLeaseUseCaseRequest(
                user_id=user_id,
                model_identifier=model,
                owner_id=owner_id,
                command_id=uuid.uuid4(),
            )
        )
        acquired_leases.append((response.lease.lease_id, owner_id))
        return response

    try:
        responses = await asyncio.gather(
            *(acquire(engine, owner_id) for engine, owner_id in zip(engines, owner_ids, strict=True))
        )
        assert len({response.lease.lease_id for response in responses}) == 2
        assert {response.lease.owner_id for response in responses} == set(owner_ids)
    finally:
        for lease_id, owner_id in acquired_leases:
            await ReleaseModelLeaseUseCase(
                SqlAlchemyUnitOfWork(lambda: AsyncSession(bind=engines[0], expire_on_commit=False))
            ).execute(
                ReleaseModelLeaseUseCaseRequest(
                    user_id=user_id,
                    lease_id=lease_id,
                    model_identifier=model,
                    owner_id=owner_id,
                )
            )
        await asyncio.gather(*(engine.dispose() for engine in engines))


@pytest.mark.asyncio
async def test_model_lease_renew_usecase_extends_expiry_through_production_uow(
    integration_database_url: str,
) -> None:
    """Renew / matching lease and db_now < expires_at, production UoW wiring."""
    user_id = await create_committed_user(integration_database_url)
    model = ModelIdentifier.parse("provider/renew-wiring")
    owner_id = uuid.uuid4()
    engine = create_async_engine(integration_database_url, echo=False)

    def session_factory() -> AsyncSession:
        return AsyncSession(bind=engine, expire_on_commit=False)

    lease_id: uuid.UUID | None = None
    try:
        acquired = await AcquireModelLeaseUseCase(SqlAlchemyUnitOfWork(session_factory)).execute(
            AcquireModelLeaseUseCaseRequest(
                user_id=user_id,
                model_identifier=model,
                owner_id=owner_id,
                command_id=uuid.uuid4(),
            )
        )
        lease_id = acquired.lease.lease_id

        renewed = await RenewModelLeaseUseCase(SqlAlchemyUnitOfWork(session_factory)).execute(
            RenewModelLeaseUseCaseRequest(
                user_id=user_id,
                lease_id=acquired.lease.lease_id,
                model_identifier=model,
                owner_id=owner_id,
            )
        )

        assert renewed.lease.lease_id == acquired.lease.lease_id
        assert renewed.lease.expires_at > acquired.lease.expires_at
    finally:
        if lease_id is not None:
            await ReleaseModelLeaseUseCase(SqlAlchemyUnitOfWork(session_factory)).execute(
                ReleaseModelLeaseUseCaseRequest(
                    user_id=user_id,
                    lease_id=lease_id,
                    model_identifier=model,
                    owner_id=owner_id,
                )
            )
        await engine.dispose()


@pytest.mark.asyncio
async def test_model_lease_release_usecase_removes_lease_through_production_uow(
    integration_database_url: str,
) -> None:
    """Release / matching active lease, production UoW wiring."""
    user_id = await create_committed_user(integration_database_url)
    model = ModelIdentifier.parse("provider/release-wiring")
    owner_id = uuid.uuid4()
    engine = create_async_engine(integration_database_url, echo=False)

    def session_factory() -> AsyncSession:
        return AsyncSession(bind=engine, expire_on_commit=False)

    try:
        acquired = await AcquireModelLeaseUseCase(SqlAlchemyUnitOfWork(session_factory)).execute(
            AcquireModelLeaseUseCaseRequest(
                user_id=user_id,
                model_identifier=model,
                owner_id=owner_id,
                command_id=uuid.uuid4(),
            )
        )

        released = await ReleaseModelLeaseUseCase(SqlAlchemyUnitOfWork(session_factory)).execute(
            ReleaseModelLeaseUseCaseRequest(
                user_id=user_id,
                lease_id=acquired.lease.lease_id,
                model_identifier=model,
                owner_id=owner_id,
            )
        )

        assert released.released is True
        async with AsyncSession(bind=engine, expire_on_commit=False) as session:
            repository = ModelLeaseRepositoryImpl(session)
            assert await repository.list_active(user_id=user_id) == []
    finally:
        await engine.dispose()
