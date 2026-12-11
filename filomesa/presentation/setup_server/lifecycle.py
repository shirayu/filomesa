"""Minimal lifespan for the setup-only server: no migration/epoch/recovery checks."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.value_objects.installation import InstallationStatus
from filomesa.infrastructure.database.connection import DatabaseManager
from filomesa.infrastructure.database.repositories.installation import InstallationRepositoryImpl
from filomesa.infrastructure.security.password_hasher import BoundedPasswordHasher
from filomesa.infrastructure.security.services import PasswordSecurityService


async def _stop_when_setup_is_already_complete(app: FastAPI, db_manager: DatabaseManager) -> None:
    """Let a recreated one-shot setup service release the normal app on restart."""
    server = getattr(app.state, "uvicorn_server", None)
    if server is None:
        return
    async with AsyncSession(db_manager.engine) as session:
        state = await InstallationRepositoryImpl(session).get()
    if state is not None and state.status is InstallationStatus.COMPLETED:
        app.state.setup_completed = True
        server.should_exit = True


@asynccontextmanager
async def setup_server_lifespan(app: FastAPI) -> AsyncGenerator[None]:
    """Open the runtime-only database connection and a bounded password hasher.

    Deliberately does not run migration-head checks, runtime-write-epoch
    readiness, the recovery sweep, or the maintenance scheduler: the setup
    server never touches PROTECTED_TABLES and completes exactly once before
    exiting, so none of the normal app's steady-state machinery applies.
    """
    db_manager = DatabaseManager(app.state.setup_database_url)
    app.state.db_manager = db_manager
    app.state.password_hasher = BoundedPasswordHasher(PasswordSecurityService())
    app.state.setup_completed = False
    try:
        await _stop_when_setup_is_already_complete(app, db_manager)
        yield
    finally:
        app.state.password_hasher.close()
        await db_manager.close()


__all__ = ["setup_server_lifespan"]
