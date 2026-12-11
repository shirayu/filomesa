"""Password service and bounded async hasher dependency providers."""

from fastapi import Request

from filomesa.domain.services.password_service import PasswordHasherInterface, PasswordServiceInterface


def get_password_service(request: Request) -> PasswordServiceInterface:
    """Get password service dependency."""
    return request.app.state.password_service


def get_password_hasher(request: Request) -> PasswordHasherInterface:
    """Get the bounded async password hasher dependency."""
    return request.app.state.password_hasher


def get_login_password_hasher(request: Request) -> PasswordHasherInterface:
    """Get the anonymous-login-only bounded password hasher."""
    return request.app.state.login_password_hasher
