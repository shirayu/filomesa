"""Refresh session repository interface."""

from datetime import datetime
from typing import Protocol, runtime_checkable

from filomesa.domain.entities.refresh_session import RefreshSession
from filomesa.domain.value_objects.identifiers import RefreshSessionId, RefreshTokenFamilyId, UserId
from filomesa.domain.value_objects.refresh_token import RefreshTokenHash


@runtime_checkable
class RefreshSessionCreatorRepositoryInterface(Protocol):
    """Minimal interface for creating refresh sessions."""

    async def add(self, refresh_session: RefreshSession) -> RefreshSession:
        """Persist a new refresh session."""
        ...  # pragma: no cover


@runtime_checkable
class RefreshSessionUserRevokerRepositoryInterface(Protocol):
    """Minimal interface for revoking refresh sessions for one user."""

    async def revoke_all_for_user(self, user_id: UserId, revoked_at: datetime) -> int:
        """Revoke all active refresh sessions for a user."""
        ...  # pragma: no cover


@runtime_checkable
class RefreshSessionTargetRevokerRepositoryInterface(Protocol):
    """Minimal interface for revoking one refresh session."""

    async def revoke(self, refresh_session_id: RefreshSessionId, revoked_at: datetime) -> bool:
        """Revoke one active refresh session."""
        ...  # pragma: no cover


@runtime_checkable
class RefreshSessionRepositoryInterface(
    RefreshSessionCreatorRepositoryInterface,
    RefreshSessionUserRevokerRepositoryInterface,
    RefreshSessionTargetRevokerRepositoryInterface,
    Protocol,
):
    """Repository operations for refresh sessions."""

    async def get_by_id(self, refresh_session_id: RefreshSessionId) -> RefreshSession | None:
        """Get a refresh session by ID."""
        ...  # pragma: no cover

    async def get_by_token_hash(self, token_hash: RefreshTokenHash) -> RefreshSession | None:
        """Get a refresh session by token hash, including revoked sessions."""
        ...  # pragma: no cover

    async def revoke_family(self, token_family_id: RefreshTokenFamilyId, revoked_at: datetime) -> int:
        """Revoke all active sessions in a token family."""
        ...  # pragma: no cover

    async def delete_dead_families(self, *, expired_before: datetime, limit: int) -> int:
        """Delete up to ``limit`` rows of token families with no session expiring at or after the cutoff."""
        ...  # pragma: no cover
