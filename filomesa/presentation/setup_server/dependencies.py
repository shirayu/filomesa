"""Runtime-only dependency wiring for the setup-only server."""

from __future__ import annotations

from fastapi import Request

from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.services.password_service import PasswordDomainService
from filomesa.infrastructure.dependencies import get_unit_of_work
from filomesa.infrastructure.security.password_hasher import BoundedPasswordHasher
from filomesa.infrastructure.security.services import PasswordSecurityService


def get_setup_unit_of_work(request: Request) -> UnitOfWorkInterface:
    """Build a plain runtime-role Unit of Work bound to the setup server's database."""
    return get_unit_of_work(request)


def get_setup_password_service(request: Request) -> PasswordDomainService:
    """Return the app-lifetime password domain service for setup completion."""
    hasher: BoundedPasswordHasher = request.app.state.password_hasher
    return PasswordDomainService(PasswordSecurityService(), hasher)


__all__ = ["get_setup_password_service", "get_setup_unit_of_work"]
