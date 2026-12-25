"""Auth session repository interface."""

from datetime import datetime
from typing import Protocol, runtime_checkable

from filomesa.domain.entities.auth_session import AuthSession
from filomesa.domain.value_objects.auth_session_token import AuthSessionTokenHash
from filomesa.domain.value_objects.identifiers import AuthSessionId, RefreshTokenFamilyId, UserId


@runtime_checkable
class AuthSessionCreatorRepositoryInterface(Protocol):
    """Minimal interface for creating auth sessions."""

    async def add(self, auth_session: AuthSession) -> AuthSession:
        """Persist a new auth session."""
        ...  # pragma: no cover


@runtime_checkable
class AuthSessionUserRevokerRepositoryInterface(Protocol):
    """Minimal interface for revoking auth sessions for one user."""

    async def revoke_all_for_user(self, user_id: UserId, revoked_at: datetime) -> int:
        """Revoke all active auth sessions for a user."""
        ...  # pragma: no cover


@runtime_checkable
class AuthSessionFamilyRevokerRepositoryInterface(Protocol):
    """Minimal interface for revoking auth sessions for one refresh token family."""

    async def revoke_family(self, token_family_id: RefreshTokenFamilyId, revoked_at: datetime) -> int:
        """Revoke all active auth sessions linked to a refresh token family."""
        ...  # pragma: no cover


@runtime_checkable
class AuthSessionActiveQueryRepositoryInterface(Protocol):
    """Minimal interface for listing active auth sessions for one user."""

    async def list_active_for_user(self, user_id: UserId, now: datetime) -> list[AuthSession]:
        """List non-revoked, non-expired auth sessions in contract order."""
        ...  # pragma: no cover


@runtime_checkable
class AuthSessionTargetRepositoryInterface(Protocol):
    """Minimal interface for reading and revoking one auth session."""

    async def get_by_id(self, auth_session_id: AuthSessionId) -> AuthSession | None:
        """Get an auth session by ID."""
        ...  # pragma: no cover

    async def revoke(self, auth_session_id: AuthSessionId, revoked_at: datetime) -> bool:
        """Revoke one active auth session."""
        ...  # pragma: no cover


@runtime_checkable
class AuthSessionRepositoryInterface(
    AuthSessionCreatorRepositoryInterface,
    AuthSessionUserRevokerRepositoryInterface,
    AuthSessionFamilyRevokerRepositoryInterface,
    AuthSessionActiveQueryRepositoryInterface,
    AuthSessionTargetRepositoryInterface,
    Protocol,
):
    """Repository operations for auth sessions."""

    async def get_by_token_hash(self, token_hash: AuthSessionTokenHash) -> AuthSession | None:
        """Get an auth session by token hash, including expired or revoked sessions."""
        ...  # pragma: no cover

    async def touch_last_seen(self, auth_session_id: AuthSessionId, last_seen_at: datetime) -> bool:
        """Persist an explicit last_seen_at observation."""
        ...  # pragma: no cover

    async def delete_expired(self, *, expired_before: datetime, limit: int) -> int:
        """Delete up to ``limit`` sessions that expired before the cutoff, returning the count."""
        ...  # pragma: no cover
