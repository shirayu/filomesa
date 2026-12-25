"""Refresh session repository stubs for unit tests."""

from datetime import datetime

from filomesa.domain.entities.refresh_session import RefreshSession
from filomesa.domain.repositories.refresh_session_repository import RefreshSessionRepositoryInterface
from filomesa.domain.value_objects.identifiers import RefreshSessionId, RefreshTokenFamilyId, UserId
from filomesa.domain.value_objects.refresh_token import RefreshTokenHash


class StubRefreshSessionRepository(RefreshSessionRepositoryInterface):
    """In-memory refresh session repository."""

    def __init__(self) -> None:
        self.sessions: dict[RefreshSessionId, RefreshSession] = {}

    async def add(self, refresh_session: RefreshSession) -> RefreshSession:
        if refresh_session.id is None:
            raise AssertionError("Refresh session ID is required in the stub repository")
        self.sessions[refresh_session.id] = refresh_session
        return refresh_session

    async def get_by_id(self, refresh_session_id: RefreshSessionId) -> RefreshSession | None:
        return self.sessions.get(refresh_session_id)

    async def get_by_token_hash(self, token_hash: RefreshTokenHash) -> RefreshSession | None:
        return next((session for session in self.sessions.values() if session.token_hash == token_hash), None)

    async def revoke(self, refresh_session_id: RefreshSessionId, revoked_at: datetime) -> bool:
        session = self.sessions.get(refresh_session_id)
        if session is None or session.revoked_at is not None:
            return False
        session.revoked_at = revoked_at
        return True

    async def revoke_family(self, token_family_id: RefreshTokenFamilyId, revoked_at: datetime) -> int:
        sessions = [session for session in self.sessions.values() if session.token_family_id == token_family_id]
        return self._revoke_sessions(sessions, revoked_at)

    async def revoke_all_for_user(self, user_id: UserId, revoked_at: datetime) -> int:
        sessions = [session for session in self.sessions.values() if session.user_id == user_id]
        return self._revoke_sessions(sessions, revoked_at)

    def _revoke_sessions(self, sessions: list[RefreshSession], revoked_at: datetime) -> int:
        count = 0
        for session in sessions:
            if session.revoked_at is None:
                session.revoked_at = revoked_at
                count += 1
        return count

    async def delete_dead_families(self, *, expired_before: datetime, limit: int) -> int:
        raise NotImplementedError("retention cleanup is covered by integration tests or mocks")
