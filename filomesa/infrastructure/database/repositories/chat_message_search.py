from typing import Any, cast

from sqlalchemy import and_, case, or_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import Select
from sqlalchemy.sql.elements import ColumnElement
from sqlmodel import asc, desc, func, select

from filomesa.domain.constants import PaginationSettings
from filomesa.domain.entities.chat_message import ChatMessage as DomainChatMessage
from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_message_search import CrossSessionChatMessageSearchResult
from filomesa.domain.value_objects.identifiers import SessionId, UserId
from filomesa.domain.value_objects.message_role import MessageRole as DomainMessageRole
from filomesa.domain.value_objects.message_search_target import MessageSearchTarget
from filomesa.infrastructure.database.models import ChatMessage as InfraChatMessage
from filomesa.infrastructure.database.models import ChatSession as InfraChatSession
from filomesa.infrastructure.database.models import MessageRole as InfraMessageRole


class ChatMessageSearchMixin:
    """Search utilities for ChatMessageRepositoryImpl."""

    _db: AsyncSession

    def _convert_message_to_domain_entity(
        self, infra_message: InfraChatMessage
    ) -> DomainChatMessage:  # pragma: no cover
        """Implemented in concrete repository."""
        raise AppException(ServerErrorCode.INTERNAL_ERROR, "_convert_message_to_domain_entity is not implemented")

    async def search_session_messages(
        self,
        session_id: SessionId,
        query: list[str],
        role: DomainMessageRole | None = None,
        target: MessageSearchTarget | None = None,
        offset: int = 0,
        limit: int = PaginationSettings.DEFAULT_PAGE_SIZE,
    ) -> list[DomainChatMessage]:
        """Search messages in a chat session by content."""
        stmt = self._build_search_stmt(session_id, query, role, target).order_by(
            desc(InfraChatMessage.created_at), asc(InfraChatMessage.id)
        )

        if offset > 0:
            stmt = stmt.offset(offset)
        if limit > 0:
            stmt = stmt.limit(limit)

        result = await self._db.execute(stmt)
        infra_messages = result.scalars().all()
        return [self._convert_message_to_domain_entity(message) for message in infra_messages]

    async def count_search_results(
        self,
        session_id: SessionId,
        query: list[str],
        role: DomainMessageRole | None = None,
        target: MessageSearchTarget | None = None,
    ) -> int:
        """Count matching messages in a chat session."""
        stmt = self._build_search_stmt(
            session_id,
            query,
            role,
            target,
            base_select=select(func.count()).select_from(InfraChatMessage),
        )

        result = await self._db.execute(stmt)
        return result.scalar() or 0

    async def search_user_messages(
        self,
        user_id: UserId,
        query: list[str],
        role: DomainMessageRole | None = None,
        offset: int = 0,
        limit: int = PaginationSettings.DEFAULT_PAGE_SIZE,
    ) -> list[CrossSessionChatMessageSearchResult]:
        """Search message content and session titles, one representative hit per session."""
        ranked = self._build_user_search_candidates(user_id, query, role).subquery("ranked")
        join_condition = cast("ColumnElement[bool]", InfraChatMessage.id == ranked.c.message_id)
        stmt = (
            select(InfraChatMessage, ranked.c.session_title)
            .join(ranked, join_condition)
            .where(ranked.c.rank == 1)
            .order_by(desc(ranked.c.created_at), asc(ranked.c.message_id))
            .offset(offset)
            .limit(limit)
        )
        result = await self._db.execute(stmt)
        return [
            CrossSessionChatMessageSearchResult(
                message=self._convert_message_to_domain_entity(message),
                session_title=session_title,
            )
            for message, session_title in result.all()
        ]

    async def count_user_search_results(
        self,
        user_id: UserId,
        query: list[str],
        role: DomainMessageRole | None = None,
    ) -> int:
        """Count matching sessions (one representative hit per session) for a user."""
        ranked = self._build_user_search_candidates(user_id, query, role).subquery("ranked")
        stmt = select(func.count()).select_from(ranked).where(ranked.c.rank == 1)
        result = await self._db.execute(stmt)
        return int(result.scalar() or 0)

    def _build_search_stmt(
        self,
        session_id: SessionId,
        query: list[str],
        role: DomainMessageRole | None,
        target: MessageSearchTarget | None,
        base_select: Select[Any] = select(InfraChatMessage),
    ) -> Select[Any]:
        """Build a case-insensitive search statement shared by search/count."""
        terms = _normalize_terms(query)
        if not terms:
            raise AppException(ServerErrorCode.INTERNAL_ERROR, "Search query cannot be empty")

        join_condition = cast("ColumnElement[bool]", InfraChatSession.id == InfraChatMessage.session_id)
        stmt = base_select.join(InfraChatSession, join_condition)
        session_filter = cast("ColumnElement[bool]", InfraChatMessage.session_id == session_id)
        stmt = stmt.where(session_filter)  # pyright: ignore[reportArgumentType]  # SQLAlchemy typing quirks

        content_expr = func.lower(InfraChatMessage.text_content)  # pyright: ignore[reportAttributeAccessIssue]  # SQLAlchemy func exposes dynamic attributes
        title_expr = func.lower(func.coalesce(InfraChatSession.title, ""))  # pyright: ignore[reportAttributeAccessIssue]  # SQLAlchemy func exposes dynamic attributes
        for normalized_term in terms:
            if target == MessageSearchTarget.TITLE:
                term_filter = title_expr.like(_literal_like_pattern(normalized_term), escape="\\")  # pyright: ignore[reportUnknownArgumentType]  # SQLAlchemy ColumnElement typing
            elif target == MessageSearchTarget.CONTENT:
                term_filter = content_expr.like(_literal_like_pattern(normalized_term), escape="\\")  # pyright: ignore[reportUnknownArgumentType]  # SQLAlchemy ColumnElement typing
            else:
                term_filter = or_(
                    content_expr.like(_literal_like_pattern(normalized_term), escape="\\"),
                    title_expr.like(_literal_like_pattern(normalized_term), escape="\\"),
                )  # pyright: ignore[reportUnknownArgumentType]  # SQLAlchemy ColumnElement typing
            stmt = stmt.where(term_filter)  # pyright: ignore[reportArgumentType]  # SQLAlchemy typing quirks
        if role is not None:
            role_filter = cast("ColumnElement[bool]", InfraChatMessage.role == InfraMessageRole(role.value))
            stmt = stmt.where(role_filter)
        return stmt

    def _build_user_search_candidates(
        self,
        user_id: UserId,
        query: list[str],
        role: DomainMessageRole | None,
    ) -> Select[Any]:
        """Build an owner-scoped content-or-title search, ranked to one row per session.

        Every message row in a session whose title matches is a candidate (title is
        session-level, so it matches uniformly across the session's messages); a message
        whose own content also matches is ranked first, otherwise the most recent message
        stands in as the session's representative hit.
        """
        terms = _normalize_terms(query)
        if not terms:
            raise AppException(ServerErrorCode.INTERNAL_ERROR, "Search query cannot be empty")

        join_condition = cast("ColumnElement[bool]", InfraChatSession.id == InfraChatMessage.session_id)
        content_expr = cast("ColumnElement[Any]", func.lower(InfraChatMessage.text_content))
        title_expr = cast("ColumnElement[Any]", func.lower(func.coalesce(InfraChatSession.title, "")))
        message_id_col = cast("ColumnElement[Any]", InfraChatMessage.id)
        session_id_col = cast("ColumnElement[Any]", InfraChatMessage.session_id)
        created_at_col = cast("ColumnElement[Any]", InfraChatMessage.created_at)
        session_title_col = cast("ColumnElement[Any]", InfraChatSession.title)

        content_match = and_(*[content_expr.like(_literal_like_pattern(term), escape="\\") for term in terms])
        title_match = and_(*[title_expr.like(_literal_like_pattern(term), escape="\\") for term in terms])

        rank_col = (
            func.row_number()
            .over(
                partition_by=session_id_col,
                order_by=(
                    asc(case((content_match, 0), else_=1)),
                    desc(created_at_col),
                    asc(message_id_col),
                ),
            )
            .label("rank")
        )
        base_stmt: Select[Any] = select(
            message_id_col.label("message_id"),
            session_id_col.label("session_id"),
            created_at_col.label("created_at"),
            session_title_col.label("session_title"),
        ).add_columns(rank_col)
        stmt = (
            base_stmt.join(InfraChatSession, join_condition)
            .where(cast("ColumnElement[bool]", InfraChatSession.user_id == user_id))
            .where(or_(content_match, title_match))
        )
        if role is not None:
            role_filter = cast("ColumnElement[bool]", InfraChatMessage.role == InfraMessageRole(role.value))
            stmt = stmt.where(role_filter)
        return stmt


def _normalize_terms(query: list[str]) -> list[str]:
    """Normalize literal AND-search terms without silently accepting empty input."""
    return [term.strip().lower() for term in query if term.strip()]


def _literal_like_pattern(value: str) -> str:
    """Build a SQL LIKE pattern where user input remains literal."""
    escaped = value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"
