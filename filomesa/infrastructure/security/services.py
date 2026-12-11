"""Security service implementations for password and opaque token management."""

from __future__ import annotations

import hashlib
import hmac
import logging
import secrets
import string
from hmac import compare_digest

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from filomesa.domain.auth.security import PasswordManagerInterface
from filomesa.domain.constants import PasswordValidationSettings, SecuritySettings
from filomesa.domain.services.auth_session_token_service import AuthSessionTokenServiceInterface
from filomesa.domain.services.password_service import PasswordServiceInterface
from filomesa.domain.services.refresh_token_service import RefreshTokenServiceInterface
from filomesa.domain.value_objects.auth_session_token import (
    AuthSessionTokenHash,
    AuthSessionTokenSettings,
    PlainAuthSessionToken,
)
from filomesa.domain.value_objects.refresh_token import PlainRefreshToken, RefreshTokenHash, RefreshTokenSettings
from filomesa.domain.value_objects.user_credentials import UserCredentials

logger = logging.getLogger(__name__)


_PASSWORD_HASHER = PasswordHasher(time_cost=2, memory_cost=19_456, parallelism=1, hash_len=32, salt_len=16)


class PasswordSecurityService(PasswordServiceInterface, PasswordManagerInterface):
    """Unified password service providing hashing, verification, and helpers."""

    @staticmethod
    def hash_password(password: str) -> str:
        """Hash the complete password using the configured Argon2id parameters."""
        return _PASSWORD_HASHER.hash(password)

    @staticmethod
    def verify_password(plain_password: str, hashed_password: str) -> bool:
        """Verify only an Argon2id encoded hash against the complete password."""
        if not hashed_password.startswith("$argon2id$"):
            return False
        try:
            return _PASSWORD_HASHER.verify(hashed_password, plain_password)
        except (InvalidHashError, VerificationError, VerifyMismatchError, ValueError, TypeError) as exc:
            logger.warning("Password verification failed: %s", exc.__class__.__name__)
            return False

    @staticmethod
    def is_strong_password(password: str) -> bool:
        """Check if a password satisfies domain strength requirements."""
        try:
            UserCredentials.validate_password(password)
            return True
        except ValueError:
            return False

    @staticmethod
    def generate_default_password() -> str:
        """Generate a secure default password with guaranteed entropy."""
        letters = string.ascii_letters
        digits = string.digits
        special = PasswordValidationSettings.SPECIAL_CHARS

        alphabet = letters + digits + special
        password_chars = [
            secrets.choice(letters),
            secrets.choice(digits),
        ]
        remaining = SecuritySettings.GENERATED_PASSWORD_LENGTH - len(password_chars)
        password_chars.extend(secrets.choice(alphabet) for _ in range(remaining))
        secrets.SystemRandom().shuffle(password_chars)
        return "".join(password_chars)


class RefreshTokenSecurityService(RefreshTokenServiceInterface):
    """Refresh token generator and HMAC-SHA256 hashing service."""

    def __init__(self, pepper: str):
        if not pepper:
            raise ValueError("refresh token hash pepper is required")
        self._pepper = pepper.encode("utf-8")

    def generate_secure_token(self, nbytes: int = RefreshTokenSettings.TOKEN_BYTES) -> PlainRefreshToken:
        """Generate a cryptographically secure refresh token."""
        return PlainRefreshToken.validate(secrets.token_urlsafe(nbytes))

    def hash_token(self, token: PlainRefreshToken) -> RefreshTokenHash:
        """Hash a refresh token using HMAC-SHA256 with the configured pepper."""
        digest = hmac.new(self._pepper, str(token).encode("utf-8"), hashlib.sha256).hexdigest()
        return RefreshTokenHash.validate(digest)

    def verify_token(self, token: PlainRefreshToken, token_hash: RefreshTokenHash) -> bool:
        """Verify a refresh token against a stored hash using constant-time comparison."""
        return compare_digest(self.hash_token(token), token_hash)


class AuthSessionTokenSecurityService(AuthSessionTokenServiceInterface):
    """Auth session token generator and HMAC-SHA256 hashing service."""

    def __init__(self, pepper: str):
        if not pepper:
            raise ValueError("auth session token hash pepper is required")
        self._pepper = pepper.encode("utf-8")

    def generate_secure_token(self, nbytes: int = AuthSessionTokenSettings.TOKEN_BYTES) -> PlainAuthSessionToken:
        """Generate a cryptographically secure auth session token."""
        return PlainAuthSessionToken.validate(secrets.token_urlsafe(nbytes))

    def hash_token(self, token: PlainAuthSessionToken) -> AuthSessionTokenHash:
        """Hash an auth session token using HMAC-SHA256 with the configured pepper."""
        digest = hmac.new(self._pepper, str(token).encode("utf-8"), hashlib.sha256).hexdigest()
        return AuthSessionTokenHash.validate(digest)

    def verify_token(self, token: PlainAuthSessionToken, token_hash: AuthSessionTokenHash) -> bool:
        """Verify an auth session token against a stored hash using constant-time comparison."""
        return compare_digest(self.hash_token(token), token_hash)


__all__ = [
    "AuthSessionTokenSecurityService",
    "PasswordSecurityService",
    "RefreshTokenSecurityService",
]
