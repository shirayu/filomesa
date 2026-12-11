"""Preview loading for persisted chat sessions."""

from typing import Any, cast

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement
from sqlmodel import asc, select

from filomesa.domain.constants import ChatHistorySettings
from filomesa.domain.value_objects.content_part_operations import extract_history_preview, parse_content_part
from filomesa.domain.value_objects.identifiers import SessionId
from filomesa.infrastructure.database.models import ChatMessage as InfraChatMessage


class ChatSessionPreviewMixin:
    """Load bounded display previews without expanding the session list payload."""

    _db: AsyncSession

    async def _load_previews(self, session_ids: list[SessionId]) -> dict[SessionId, str | None]:
        if not session_ids:
            return {}
        session_id_column = cast(ColumnElement[Any], InfraChatMessage.session_id)
        parts_column = cast(ColumnElement[Any], InfraChatMessage.parts)
        role_column = cast(ColumnElement[Any], InfraChatMessage.role)
        stmt = (
            select(session_id_column, parts_column)
            .where(
                session_id_column.in_(session_ids),
                role_column.in_(("user", "assistant")),
            )
            .order_by(asc(InfraChatMessage.created_at), asc(InfraChatMessage.id))
        )
        result = await self._db.execute(stmt)
        previews: dict[SessionId, str | None] = {}
        for session_id, raw_parts in result.all():
            if session_id in previews:
                continue
            try:
                raw_part_list = cast(list[object], raw_parts or [])
                parts = [parse_content_part(part) for part in raw_part_list]
                preview = extract_history_preview(parts, ChatHistorySettings.PREVIEW_CODEPOINT_LIMIT)
            except Exception:
                preview = None
            if preview is not None:
                previews[session_id] = preview
        return previews
