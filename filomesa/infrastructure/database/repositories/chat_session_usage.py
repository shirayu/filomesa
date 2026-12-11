"""Token usage query for chat sessions."""

from sqlalchemy.ext.asyncio import AsyncSession


class ChatSessionUsageMixin:
    """Load aggregate token usage from persisted message results."""

    _db: AsyncSession
