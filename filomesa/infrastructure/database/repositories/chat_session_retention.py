"""Retention queries and cleanup commands for chat session repository."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import col, select

from filomesa.domain.value_objects.chat_session import ChatSession as DomainChatSession
from filomesa.infrastructure.database.models import ChatSession as InfraChatSession
from filomesa.infrastructure.database.repositories.chat_session_helpers import (
    convert_session_to_domain_entity,
)


class ChatSessionRetentionMixin:
    _db: AsyncSession

    async def list_sessions_older_than(self, older_than: datetime, limit: int) -> list[DomainChatSession]:
        stmt = (
            select(InfraChatSession)
            .where(InfraChatSession.last_activity < older_than)
            .order_by(col(InfraChatSession.last_activity))
            .limit(limit)
        )
        result = await self._db.execute(stmt)
        return [convert_session_to_domain_entity(session) for session in result.scalars().all()]
