"""Refresh token domain service and port."""

from typing import Protocol, runtime_checkable

from filomesa.domain.value_objects.refresh_token import PlainRefreshToken, RefreshTokenHash, RefreshTokenSettings


@runtime_checkable
class RefreshTokenServiceInterface(Protocol):
    """Infrastructure port for refresh token generation and hashing."""

    def generate_secure_token(self, nbytes: int = RefreshTokenSettings.TOKEN_BYTES) -> PlainRefreshToken:
        """Generate a cryptographically secure refresh token."""
        ...  # pragma: no cover

    def hash_token(self, token: PlainRefreshToken) -> RefreshTokenHash:
        """Hash a refresh token for storage."""
        ...  # pragma: no cover

    def verify_token(self, token: PlainRefreshToken, token_hash: RefreshTokenHash) -> bool:
        """Verify a refresh token against a stored hash."""
        ...  # pragma: no cover


class RefreshTokenDomainService:
    """Domain service for refresh token security operations."""

    def __init__(self, refresh_token_service: RefreshTokenServiceInterface) -> None:
        self._refresh_token_service = refresh_token_service

    def create_token_pair(self) -> tuple[PlainRefreshToken, RefreshTokenHash]:
        """Generate a plain refresh token and its storage hash."""
        token = self._refresh_token_service.generate_secure_token()
        return token, self._refresh_token_service.hash_token(token)

    def hash_token(self, token: PlainRefreshToken) -> RefreshTokenHash:
        """Hash a provided refresh token."""
        return self._refresh_token_service.hash_token(token)

    def authenticate_token(self, token: PlainRefreshToken, token_hash: RefreshTokenHash) -> bool:
        """Verify a provided refresh token against a stored hash."""
        return self._refresh_token_service.verify_token(token, token_hash)
