"""Refresh session repository implementation."""

from datetime import datetime
from typing import Any, cast

from sqlalchemy import delete, exists
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased
from sqlalchemy.sql.elements import ColumnElement
from sqlmodel import select, update

from filomesa.domain.entities.refresh_session import RefreshSession as DomainRefreshSession
from filomesa.domain.repositories.refresh_session_repository import RefreshSessionRepositoryInterface
from filomesa.domain.value_objects.identifiers import RefreshSessionId, RefreshTokenFamilyId, UserId
from filomesa.domain.value_objects.refresh_token import RefreshTokenHash
from filomesa.infrastructure.database.models import AuthSession as AuthSessionModel
from filomesa.infrastructure.database.models import RefreshSession as RefreshSessionModel


class RefreshSessionRepository(RefreshSessionRepositoryInterface):
    """Repository for refresh session database operations."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def add(self, refresh_session: DomainRefreshSession) -> DomainRefreshSession:
        """Persist a new refresh session."""
        model_data = refresh_session.model_dump(exclude={"token_hash"}, exclude_none=True)
        model = RefreshSessionModel(**model_data, token_hash=str(refresh_session.token_hash))
        self.db.add(model)
        await self.db.flush()
        await self.db.refresh(model)
        return self._convert_to_domain_entity(model)

    async def get_by_id(self, refresh_session_id: RefreshSessionId) -> DomainRefreshSession | None:
        """Get a refresh session by ID."""
        session_filter = cast("ColumnElement[bool]", RefreshSessionModel.id == refresh_session_id)
        stmt = select(RefreshSessionModel).where(session_filter)
        result = await self.db.execute(stmt)
        model = result.scalar_one_or_none()
        if model is None:
            return None
        return self._convert_to_domain_entity(model)

    async def get_by_token_hash(self, token_hash: RefreshTokenHash) -> DomainRefreshSession | None:
        """Get a refresh session by token hash, including revoked sessions."""
        token_hash_filter = cast("ColumnElement[bool]", RefreshSessionModel.token_hash == str(token_hash))
        stmt = select(RefreshSessionModel).where(token_hash_filter)
        result = await self.db.execute(stmt)
        model = result.scalar_one_or_none()
        if model is None:
            return None
        return self._convert_to_domain_entity(model)

    async def revoke(self, refresh_session_id: RefreshSessionId, revoked_at: datetime) -> bool:
        """Revoke one refresh session."""
        session_filter = cast("ColumnElement[bool]", RefreshSessionModel.id == refresh_session_id)
        active_filter = cast("ColumnElement[bool]", cast("Any", RefreshSessionModel.revoked_at).is_(None))
        stmt = (
            update(RefreshSessionModel)
            .where(session_filter, active_filter)
            .values(revoked_at=revoked_at)
            .execution_options(synchronize_session=False)
        )
        result = await self.db.execute(stmt)
        await self.db.flush()
        rowcount = cast("int", cast("Any", result).rowcount)
        return rowcount == 1

    async def revoke_family(self, token_family_id: RefreshTokenFamilyId, revoked_at: datetime) -> int:
        """Revoke all active refresh sessions in a token family with one UPDATE."""
        family_filter = cast("ColumnElement[bool]", RefreshSessionModel.token_family_id == token_family_id)
        return await self._revoke_active(family_filter, revoked_at)

    async def revoke_all_for_user(self, user_id: UserId, revoked_at: datetime) -> int:
        """Revoke all active refresh sessions for a user with one UPDATE."""
        user_filter = cast("ColumnElement[bool]", RefreshSessionModel.user_id == user_id)
        return await self._revoke_active(user_filter, revoked_at)

    async def _revoke_active(self, scope_filter: ColumnElement[bool], revoked_at: datetime) -> int:
        """Revoke unrevoked rows matching the scope and return the affected row count.

        `synchronize_session="fetch"` keeps rows already loaded in this AsyncSession consistent
        (RETURNING on PostgreSQL, so no extra statement).
        """
        active_filter = cast("ColumnElement[bool]", cast("Any", RefreshSessionModel.revoked_at).is_(None))
        stmt = (
            update(RefreshSessionModel)
            .where(scope_filter, active_filter)
            .values(revoked_at=revoked_at)
            .execution_options(synchronize_session="fetch")
        )
        result = await self.db.execute(stmt)
        await self.db.flush()
        return cast("int", cast("Any", result).rowcount)

    async def delete_dead_families(self, *, expired_before: datetime, limit: int) -> int:
        """Delete up to ``limit`` rows of token families with no session expiring at or after the cutoff.

        Reuse detection revokes a whole family when an old refresh token is
        presented, expired or not, so a row stays for as long as anything in its
        family could still be revoked.
        """
        family = cast("Any", RefreshSessionModel.token_family_id)
        sibling = aliased(RefreshSessionModel)
        retained_refresh = exists().where(
            cast("Any", sibling.token_family_id) == family, cast("Any", sibling.expires_at) >= expired_before
        )
        retained_access = exists().where(
            cast("Any", AuthSessionModel.token_family_id) == family,
            cast("Any", AuthSessionModel.expires_at) >= expired_before,
        )
        candidates = await self.db.execute(
            select(cast("Any", RefreshSessionModel.id))
            .where(
                cast("ColumnElement[bool]", RefreshSessionModel.expires_at < expired_before),
                ~retained_refresh,
                ~retained_access,
            )
            .order_by(cast("Any", RefreshSessionModel.expires_at))
            .limit(limit)
        )
        expired: list[RefreshSessionId] = list(candidates.scalars().all())
        if not expired:
            return 0
        result = await self.db.execute(
            delete(RefreshSessionModel).where(cast("Any", RefreshSessionModel.id).in_(expired))
        )
        return cast("int", cast("Any", result).rowcount)

    def _convert_to_domain_entity(self, model: RefreshSessionModel) -> DomainRefreshSession:
        """Convert infrastructure model to domain entity."""
        return DomainRefreshSession(
            id=model.id,
            user_id=model.user_id,
            token_hash=RefreshTokenHash.validate(model.token_hash),
            token_family_id=model.token_family_id,
            expires_at=model.expires_at,
            revoked_at=model.revoked_at,
            created_at=model.created_at,
            rotated_from_id=model.rotated_from_id,
        )
