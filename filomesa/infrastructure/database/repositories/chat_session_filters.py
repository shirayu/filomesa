"""Shared ownership and filter clauses for chat session queries."""

from typing import Any, cast

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement
from sqlmodel import func, select

from filomesa.domain.value_objects.identifiers import UserId, WireModelId
from filomesa.infrastructure.database.models import ChatMessage as InfraChatMessage
from filomesa.infrastructure.database.models import ChatSession as InfraChatSession
from filomesa.infrastructure.database.repositories._json_keys import GENERATION_REQUEST_MODEL_KEY


def literal_like_pattern(value: str) -> str:
    """Build a SQL LIKE pattern where user input remains literal."""
    escaped = value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


class ChatSessionFilterMixin:
    """Apply user ownership and list filters to session statements."""

    _db: AsyncSession

    async def count_user_sessions(
        self,
        user_id: UserId,
        title_query: str | None = None,
        model_id: WireModelId | None = None,
    ) -> int:
        """Count filtered sessions without applying page limits."""
        request_column = cast(ColumnElement[Any], InfraChatMessage.generation_request)
        model_column = request_column[GENERATION_REQUEST_MODEL_KEY].as_string()
        stmt = select(func.count()).select_from(InfraChatSession).where(InfraChatSession.user_id == user_id)
        stmt = self._apply_session_filters(stmt, user_id, title_query, model_id, model_column)
        result = await self._db.execute(stmt)
        return int(result.scalar() or 0)

    def _apply_session_filters(
        self,
        stmt: Any,
        user_id: UserId,
        title_query: str | None,
        model_id: WireModelId | None,
        model_column: Any,
    ) -> Any:
        stmt = stmt.where(InfraChatSession.user_id == user_id)
        if title_query:
            stmt = stmt.where(
                func.lower(func.coalesce(InfraChatSession.title, "")).like(
                    literal_like_pattern(title_query.lower()), escape="\\"
                )
            )
        if model_id:
            model_session = select(InfraChatMessage.session_id).where(
                InfraChatMessage.session_id == InfraChatSession.id,
                model_column == model_id,
            )
            stmt = stmt.where(model_session.exists())
        return stmt
