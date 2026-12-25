"""Auth session repository stubs for unit tests."""

from datetime import datetime

from filomesa.domain.entities.auth_session import AuthSession
from filomesa.domain.repositories.auth_session_device_info_repository import AuthSessionDeviceInfoRepositoryInterface
from filomesa.domain.repositories.auth_session_repository import AuthSessionRepositoryInterface
from filomesa.domain.value_objects.auth_session_device_info import AuthSessionDeviceInfo
from filomesa.domain.value_objects.auth_session_token import AuthSessionTokenHash
from filomesa.domain.value_objects.identifiers import AuthSessionId, RefreshTokenFamilyId, UserId


class StubAuthSessionDeviceInfoRepository(AuthSessionDeviceInfoRepositoryInterface):
    """In-memory auth session device information repository."""

    def __init__(self) -> None:
        self.device_infos: dict[RefreshTokenFamilyId, AuthSessionDeviceInfo] = {}

    async def add(self, device_info: AuthSessionDeviceInfo) -> AuthSessionDeviceInfo:
        self.device_infos[device_info.token_family_id] = device_info
        return device_info

    async def list_by_token_family_ids(
        self, token_family_ids: list[RefreshTokenFamilyId]
    ) -> list[AuthSessionDeviceInfo]:
        return [self.device_infos[family_id] for family_id in token_family_ids if family_id in self.device_infos]

    async def delete_orphaned(self, *, created_before: datetime, limit: int) -> int:
        raise NotImplementedError("orphan detection needs the session tables; use an integration test or a mock")


class StubAuthSessionRepository(AuthSessionRepositoryInterface):
    """In-memory auth session repository."""

    def __init__(self) -> None:
        self.sessions: dict[AuthSessionId, AuthSession] = {}

    async def add(self, auth_session: AuthSession) -> AuthSession:
        if auth_session.id is None:
            raise AssertionError("Auth session ID is required in the stub repository")
        self.sessions[auth_session.id] = auth_session
        return auth_session

    async def get_by_id(self, auth_session_id: AuthSessionId) -> AuthSession | None:
        return self.sessions.get(auth_session_id)

    async def get_by_token_hash(self, token_hash: AuthSessionTokenHash) -> AuthSession | None:
        return next((session for session in self.sessions.values() if session.token_hash == token_hash), None)

    async def list_active_for_user(self, user_id: UserId, now: datetime) -> list[AuthSession]:
        sessions = [
            session for session in self.sessions.values() if session.user_id == user_id and session.is_active(now)
        ]
        return sorted(
            sessions,
            key=lambda session: (
                session.last_seen_at is None,
                -(session.last_seen_at.timestamp() if session.last_seen_at is not None else 0),
                session.created_at is None,
                -(session.created_at.timestamp() if session.created_at is not None else 0),
                str(session.id),
            ),
        )

    async def revoke(self, auth_session_id: AuthSessionId, revoked_at: datetime) -> bool:
        session = self.sessions.get(auth_session_id)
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

    async def touch_last_seen(self, auth_session_id: AuthSessionId, last_seen_at: datetime) -> bool:
        session = self.sessions.get(auth_session_id)
        if session is None:
            return False
        session.last_seen_at = last_seen_at
        return True

    def _revoke_sessions(self, sessions: list[AuthSession], revoked_at: datetime) -> int:
        count = 0
        for session in sessions:
            if session.revoked_at is None:
                session.revoked_at = revoked_at
                count += 1
        return count

    async def delete_expired(self, *, expired_before: datetime, limit: int) -> int:
        raise NotImplementedError("retention cleanup is covered by integration tests or mocks")
