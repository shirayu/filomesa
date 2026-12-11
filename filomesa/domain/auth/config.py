from typing import Protocol, runtime_checkable


@runtime_checkable
class AuthConfigInterface(Protocol):
    """Interface for authentication configuration."""

    @property
    def access_session_expire_seconds(self) -> int:
        """Access session expiration time in seconds."""
        ...  # pragma: no cover

    @property
    def refresh_token_expire_seconds(self) -> int:
        """Refresh token expiration time in seconds."""
        ...  # pragma: no cover
