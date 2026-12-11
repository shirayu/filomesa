"""SQLAlchemy media reference query repository."""

from datetime import datetime
from typing import Any, cast

from sqlalchemy import desc
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select

from filomesa.domain.repositories.media_reference_query import MediaReferenceQueryRepositoryInterface
from filomesa.domain.value_objects.identifiers import MediaAssetId, MessageId, SessionId, UserId
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.domain.value_objects.media_reference import MediaReference
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.infrastructure.database.chat_models import ChatMessage, ChatSession
from filomesa.infrastructure.database.media_models import ChatMessageMediaAssetModel, MediaVariantModel


class MediaReferenceQueryRepositoryImpl(MediaReferenceQueryRepositoryInterface):
    """Query storage keys for variants referenced by persisted chat messages."""

    def __init__(self, db_session: AsyncSession):
        self._db = db_session

    async def find_media_references(
        self,
        user_id: UserId,
        media_asset_id: MediaAssetId,
    ) -> list[MediaReference]:
        """Return the chat sessions/messages that reference one media asset."""
        sql_select = cast(Any, select)
        statement: Any = (
            sql_select(
                ChatSession.id,
                ChatSession.title,
                ChatMessage.id,
                ChatMessage.role,
                ChatMessage.created_at,
            )
            .select_from(ChatMessageMediaAssetModel)
            .join(ChatMessage, cast(Any, ChatMessage.id) == cast(Any, ChatMessageMediaAssetModel.chat_message_id))
            .join(ChatSession, cast(Any, ChatSession.id) == cast(Any, ChatMessage.session_id))
            .where(
                cast(Any, ChatMessageMediaAssetModel.media_asset_id) == media_asset_id,
                cast(Any, ChatMessage.user_id) == user_id,
                cast(Any, ChatSession.user_id) == user_id,
            )
            .order_by(desc(cast(Any, ChatMessage.created_at)))
        )
        rows = cast(
            list[tuple[SessionId, str | None, MessageId, MessageRole, datetime]],
            [tuple(row) for row in (await self._db.execute(statement)).all()],
        )
        return [
            MediaReference(
                session_id=session_id,
                session_title=session_title,
                message_id=message_id,
                message_role=message_role,
                created_at=created_at,
            )
            for session_id, session_title, message_id, message_role, created_at in rows
        ]

    async def find_media_keys_for_session(self, user_id: UserId, session_id: SessionId) -> set[MediaObjectKey]:
        """Return all variant keys referenced by messages in an owned session."""
        statement = (
            select(MediaVariantModel.storage_key)
            .select_from(ChatMessageMediaAssetModel)
            .join(
                ChatMessage,
                cast(Any, ChatMessage.id) == cast(Any, ChatMessageMediaAssetModel.chat_message_id),
            )
            .join(ChatSession, cast(Any, ChatSession.id) == cast(Any, ChatMessage.session_id))
            .join(
                MediaVariantModel,
                cast(Any, MediaVariantModel.media_asset_id) == cast(Any, ChatMessageMediaAssetModel.media_asset_id),
            )
            .where(
                cast(Any, ChatMessage.session_id) == session_id,
                cast(Any, ChatMessage.user_id) == user_id,
                cast(Any, ChatSession.user_id) == user_id,
            )
        )
        result = await self._db.execute(statement)
        return {MediaObjectKey.parse(storage_key) for storage_key in result.scalars().all()}
