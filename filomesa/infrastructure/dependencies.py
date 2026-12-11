from collections.abc import AsyncGenerator

from fastapi import Depends, Request
from openai import AsyncOpenAI
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.repositories.api_key_repository import ApiKeyRepositoryInterface
from filomesa.domain.repositories.user_repository import UserRepositoryInterface
from filomesa.infrastructure.database.repositories.api_key import ApiKeyRepository
from filomesa.infrastructure.database.repositories.user import UserRepository
from filomesa.infrastructure.database.unit_of_work import SqlAlchemyUnitOfWork


async def get_database(request: Request) -> AsyncGenerator[AsyncSession]:
    """Get database session from app state.

    Note: Database sessions are not cached because:
    - Each request needs its own isolated DB session
    - Sessions must be properly closed after request completion
    - Connection pooling is handled by the DB engine (stored in app.state)
    """
    db_manager = request.app.state.db_manager
    async with AsyncSession(db_manager.engine) as session:
        yield session


def get_openai_client(request: Request) -> AsyncOpenAI:
    """Get OpenAI client from app state."""
    return request.app.state.openai_client


async def get_user_repository(db: AsyncSession = Depends(get_database)) -> UserRepositoryInterface:
    """Get user repository dependency."""
    return UserRepository(db)


async def get_api_key_repository(db: AsyncSession = Depends(get_database)) -> ApiKeyRepositoryInterface:
    """Get API key repository dependency."""
    return ApiKeyRepository(db)


def get_encryption_service(request: Request):
    """Get encryption service dependency."""
    return request.app.state.encryption_service


def get_password_service(request: Request):
    """Get password service dependency."""
    return request.app.state.password_service


def get_chat_service(request: Request):
    """Get chat service dependency."""
    return request.app.state.chat_service


def get_settings(request: Request):
    """Get settings from app state."""
    return request.app.state.settings


def get_unit_of_work(request: Request) -> SqlAlchemyUnitOfWork:
    """Get Unit of Work instance for transaction management.

    Note: UnitOfWork creates its own session internally via session factory.
    This provides isolated transactions that can span multiple repository operations.
    """
    db_manager = request.app.state.db_manager

    def session_factory() -> AsyncSession:
        return AsyncSession(db_manager.engine)

    return SqlAlchemyUnitOfWork(session_factory)
