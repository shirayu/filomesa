"""Dependency providers for local credential persistence."""

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.repositories.local_credential_repository import LocalCredentialRepositoryInterface
from filomesa.infrastructure.database.repositories.local_credential import LocalCredentialRepository
from filomesa.presentation.dependencies.infrastructure_dependencies import get_database


async def get_local_credential_repository(
    db: AsyncSession = Depends(get_database),
) -> LocalCredentialRepositoryInterface:
    """Get the local credential repository dependency."""
    return LocalCredentialRepository(db)
