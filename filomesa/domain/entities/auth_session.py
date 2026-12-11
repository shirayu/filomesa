"""Auth session domain entity."""

from datetime import UTC, datetime, timedelta
from typing import Self

from pydantic import BaseModel

from filomesa.domain.value_objects.auth_session_token import AuthSessionTokenHash
from filomesa.domain.value_objects.identifiers import (
    AuthSessionId,
    RefreshSessionId,
    RefreshTokenFamilyId,
    UserId,
)

LAST_SEEN_WRITE_INTERVAL = timedelta(seconds=60)


class AuthSession(BaseModel):
    """Persisted browser access session.

    The plain auth session token is never stored on this entity. Only its hash is persisted.
    """

    id: AuthSessionId | None = None
    user_id: UserId
    token_hash: AuthSessionTokenHash
    expires_at: datetime
    revoked_at: datetime | None = None
    created_at: datetime | None = None
    last_seen_at: datetime | None = None
    refresh_session_id: RefreshSessionId | None = None
    token_family_id: RefreshTokenFamilyId | None = None

    def is_expired(self, now: datetime | None = None) -> bool:
        """Return whether the auth session is expired."""
        current_time = now or datetime.now(UTC)
        return current_time >= self.expires_at

    def is_revoked(self) -> bool:
        """Return whether the auth session has been revoked."""
        return self.revoked_at is not None

    def is_active(self, now: datetime | None = None) -> bool:
        """Return whether the auth session can be used."""
        return not self.is_revoked() and not self.is_expired(now)

    def should_persist_last_seen(self, now: datetime) -> bool:
        """Return whether the persisted activity timestamp has reached its update interval."""
        return self.last_seen_at is None or now - self.last_seen_at >= LAST_SEEN_WRITE_INTERVAL

    def revoke(self, revoked_at: datetime | None = None) -> Self:
        """Mark this session as revoked."""
        self.revoked_at = revoked_at or datetime.now(UTC)
        return self

    def mark_seen(self, seen_at: datetime | None = None) -> Self:
        """Record an explicit successful-authentication observation."""
        self.last_seen_at = seen_at or datetime.now(UTC)
        return self
