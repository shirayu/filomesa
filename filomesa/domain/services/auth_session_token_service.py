"""Auth session token domain service and port."""

from typing import Protocol, runtime_checkable

from filomesa.domain.value_objects.auth_session_token import (
    AuthSessionTokenHash,
    AuthSessionTokenSettings,
    PlainAuthSessionToken,
)


@runtime_checkable
class AuthSessionTokenServiceInterface(Protocol):
    """Infrastructure port for auth session token generation and hashing."""

    def generate_secure_token(self, nbytes: int = AuthSessionTokenSettings.TOKEN_BYTES) -> PlainAuthSessionToken:
        """Generate a cryptographically secure auth session token."""
        ...  # pragma: no cover

    def hash_token(self, token: PlainAuthSessionToken) -> AuthSessionTokenHash:
        """Hash an auth session token for storage."""
        ...  # pragma: no cover

    def verify_token(self, token: PlainAuthSessionToken, token_hash: AuthSessionTokenHash) -> bool:
        """Verify an auth session token against a stored hash."""
        ...  # pragma: no cover


class AuthSessionTokenDomainService:
    """Domain service for auth session token security operations."""

    def __init__(self, auth_session_token_service: AuthSessionTokenServiceInterface) -> None:
        self._auth_session_token_service = auth_session_token_service

    def create_token_pair(self) -> tuple[PlainAuthSessionToken, AuthSessionTokenHash]:
        """Generate a plain auth session token and its storage hash."""
        token = self._auth_session_token_service.generate_secure_token()
        return token, self._auth_session_token_service.hash_token(token)

    def hash_token(self, token: PlainAuthSessionToken) -> AuthSessionTokenHash:
        """Hash a provided auth session token."""
        return self._auth_session_token_service.hash_token(token)

    def authenticate_token(self, token: PlainAuthSessionToken, token_hash: AuthSessionTokenHash) -> bool:
        """Verify a provided auth session token against a stored hash."""
        return self._auth_session_token_service.verify_token(token, token_hash)
