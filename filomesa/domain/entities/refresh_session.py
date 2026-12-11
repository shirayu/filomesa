"""Refresh session domain entity."""

from datetime import UTC, datetime
from typing import Self

from pydantic import BaseModel

from filomesa.domain.value_objects.identifiers import RefreshSessionId, RefreshTokenFamilyId, UserId
from filomesa.domain.value_objects.refresh_token import RefreshTokenHash


class RefreshSession(BaseModel):
    """Persisted refresh token session.

    The plain refresh token is never stored on this entity. Only its hash is persisted.
    """

    id: RefreshSessionId | None = None
    user_id: UserId
    token_hash: RefreshTokenHash
    token_family_id: RefreshTokenFamilyId
    expires_at: datetime
    revoked_at: datetime | None = None
    created_at: datetime | None = None
    rotated_from_id: RefreshSessionId | None = None

    def is_expired(self, now: datetime | None = None) -> bool:
        """Return whether the refresh session is expired."""
        current_time = now or datetime.now(UTC)
        return current_time > self.expires_at

    def is_revoked(self) -> bool:
        """Return whether the refresh session has been revoked."""
        return self.revoked_at is not None

    def is_active(self, now: datetime | None = None) -> bool:
        """Return whether the refresh session can be used."""
        return not self.is_revoked() and not self.is_expired(now)

    def revoke(self, revoked_at: datetime | None = None) -> Self:
        """Mark this session as revoked."""
        self.revoked_at = revoked_at or datetime.now(UTC)
        return self
