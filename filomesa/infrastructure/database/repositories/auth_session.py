"""Auth session repository implementation."""

from datetime import datetime
from typing import Any, cast

from sqlalchemy import asc, delete, desc
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement
from sqlmodel import select, update

from filomesa.domain.entities.auth_session import AuthSession as DomainAuthSession
from filomesa.domain.repositories.auth_session_repository import AuthSessionRepositoryInterface
from filomesa.domain.value_objects.auth_session_token import AuthSessionTokenHash
from filomesa.domain.value_objects.identifiers import AuthSessionId, RefreshTokenFamilyId, UserId
from filomesa.infrastructure.database.models import AuthSession as AuthSessionModel


class AuthSessionRepository(AuthSessionRepositoryInterface):
    """Repository for auth session database operations."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def add(self, auth_session: DomainAuthSession) -> DomainAuthSession:
        """Persist a new auth session."""
        model_data = auth_session.model_dump(exclude={"token_hash"}, exclude_none=True)
        model = AuthSessionModel(**model_data, token_hash=str(auth_session.token_hash))
        self.db.add(model)
        await self.db.flush()
        await self.db.refresh(model)
        return self._convert_to_domain_entity(model)

    async def get_by_id(self, auth_session_id: AuthSessionId) -> DomainAuthSession | None:
        """Get an auth session by ID."""
        session_filter = cast("ColumnElement[bool]", AuthSessionModel.id == auth_session_id)
        stmt = select(AuthSessionModel).where(session_filter)
        result = await self.db.execute(stmt)
        model = result.scalar_one_or_none()
        if model is None:
            return None
        return self._convert_to_domain_entity(model)

    async def get_by_token_hash(self, token_hash: AuthSessionTokenHash) -> DomainAuthSession | None:
        """Get an auth session by token hash, including expired or revoked sessions."""
        token_hash_filter = cast("ColumnElement[bool]", AuthSessionModel.token_hash == str(token_hash))
        stmt = select(AuthSessionModel).where(token_hash_filter)
        result = await self.db.execute(stmt)
        model = result.scalar_one_or_none()
        if model is None:
            return None
        return self._convert_to_domain_entity(model)

    async def list_active_for_user(self, user_id: UserId, now: datetime) -> list[DomainAuthSession]:
        """List active browser sessions using the database-clock snapshot."""
        user_filter = cast("ColumnElement[bool]", AuthSessionModel.user_id == user_id)
        active_filter = cast("ColumnElement[bool]", cast("Any", AuthSessionModel.revoked_at).is_(None))
        not_expired_filter = cast("ColumnElement[bool]", AuthSessionModel.expires_at > now)
        stmt = (
            select(AuthSessionModel)
            .where(user_filter, active_filter, not_expired_filter)
            .order_by(
                desc(cast("Any", AuthSessionModel.last_seen_at)).nulls_last(),
                desc(cast("Any", AuthSessionModel.created_at)).nulls_last(),
                asc(cast("Any", AuthSessionModel.id)),
            )
        )
        result = await self.db.execute(stmt)
        return [self._convert_to_domain_entity(model) for model in result.scalars().all()]

    async def revoke(self, auth_session_id: AuthSessionId, revoked_at: datetime) -> bool:
        """Revoke one active auth session.

        Loads the row to update via identity map so that the in-memory instance
        stays consistent within the same AsyncSession (no synchronize_session gap).
        """
        session_filter = cast("ColumnElement[bool]", AuthSessionModel.id == auth_session_id)
        active_filter = cast("ColumnElement[bool]", cast("Any", AuthSessionModel.revoked_at).is_(None))
        stmt = select(AuthSessionModel).where(session_filter, active_filter)
        result = await self.db.execute(stmt)
        model = result.scalar_one_or_none()
        if model is None:
            return False
        model.revoked_at = revoked_at
        await self.db.flush()
        return True

    async def revoke_family(self, token_family_id: RefreshTokenFamilyId, revoked_at: datetime) -> int:
        """Revoke all active auth sessions in a token family with one UPDATE."""
        family_filter = cast("ColumnElement[bool]", AuthSessionModel.token_family_id == token_family_id)
        return await self._revoke_active(family_filter, revoked_at)

    async def revoke_all_for_user(self, user_id: UserId, revoked_at: datetime) -> int:
        """Revoke all active auth sessions for a user with one UPDATE."""
        user_filter = cast("ColumnElement[bool]", AuthSessionModel.user_id == user_id)
        return await self._revoke_active(user_filter, revoked_at)

    async def _revoke_active(self, scope_filter: ColumnElement[bool], revoked_at: datetime) -> int:
        """Revoke unrevoked rows matching the scope and return the affected row count.

        `synchronize_session="fetch"` keeps rows already loaded in this AsyncSession consistent
        (RETURNING on PostgreSQL, so no extra statement).
        """
        active_filter = cast("ColumnElement[bool]", cast("Any", AuthSessionModel.revoked_at).is_(None))
        stmt = (
            update(AuthSessionModel)
            .where(scope_filter, active_filter)
            .values(revoked_at=revoked_at)
            .execution_options(synchronize_session="fetch")
        )
        result = await self.db.execute(stmt)
        await self.db.flush()
        return cast("int", cast("Any", result).rowcount)

    async def touch_last_seen(self, auth_session_id: AuthSessionId, last_seen_at: datetime) -> bool:
        """Persist an explicit last_seen_at observation.

        Loads the row to update via identity map so that the in-memory instance
        stays consistent within the same AsyncSession (no synchronize_session gap).
        """
        session_filter = cast("ColumnElement[bool]", AuthSessionModel.id == auth_session_id)
        stmt = select(AuthSessionModel).where(session_filter)
        result = await self.db.execute(stmt)
        model = result.scalar_one_or_none()
        if model is None:
            return False
        model.last_seen_at = last_seen_at
        await self.db.flush()
        return True

    async def delete_expired(self, *, expired_before: datetime, limit: int) -> int:
        """Delete up to ``limit`` sessions that expired before the cutoff, returning the count."""
        candidates = await self.db.execute(
            select(cast("Any", AuthSessionModel.id))
            .where(cast("ColumnElement[bool]", AuthSessionModel.expires_at < expired_before))
            .order_by(asc(cast("Any", AuthSessionModel.expires_at)))
            .limit(limit)
        )
        expired: list[AuthSessionId] = list(candidates.scalars().all())
        if not expired:
            return 0
        result = await self.db.execute(delete(AuthSessionModel).where(cast("Any", AuthSessionModel.id).in_(expired)))
        return cast("int", cast("Any", result).rowcount)

    def _convert_to_domain_entity(self, model: AuthSessionModel) -> DomainAuthSession:
        """Convert infrastructure model to domain entity."""
        return DomainAuthSession(
            id=model.id,
            user_id=model.user_id,
            token_hash=AuthSessionTokenHash.validate(model.token_hash),
            expires_at=model.expires_at,
            revoked_at=model.revoked_at,
            created_at=model.created_at,
            last_seen_at=model.last_seen_at,
            refresh_session_id=model.refresh_session_id,
            token_family_id=model.token_family_id,
        )
