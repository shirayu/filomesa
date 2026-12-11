"""Runtime password hasher construction and shutdown helpers."""

from filomesa.infrastructure.config.settings import Settings
from filomesa.infrastructure.security.password_hasher import BoundedPasswordHasher
from filomesa.infrastructure.security.services import PasswordSecurityService


def build_password_hasher(settings: Settings) -> BoundedPasswordHasher:
    """Build the bounded async password hasher from current runtime settings."""
    hasher_settings = settings.maintenance.password_hasher
    return BoundedPasswordHasher(
        password_service=PasswordSecurityService(),
        max_workers=hasher_settings.max_workers,
        queue_limit=hasher_settings.queue_limit,
        acquire_timeout=hasher_settings.acquire_timeout,
        call_timeout=hasher_settings.call_timeout,
    )


def build_login_password_hasher(settings: Settings) -> BoundedPasswordHasher:
    """Build an independent bounded pool for anonymous login verification."""
    return build_password_hasher(settings)
