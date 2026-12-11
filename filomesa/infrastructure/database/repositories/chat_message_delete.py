import uuid
from typing import Any, cast

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement
from sqlmodel import select

from filomesa.domain.entities.chat_message import ChatMessage as DomainChatMessage
from filomesa.domain.errors.codes import ChatErrorCode, ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.repositories.chat_message_command import DeletedMessageGraph
from filomesa.domain.value_objects.durable_settlement_contract import SettledGraphSelection
from filomesa.domain.value_objects.identifiers import MessageId, SessionId, SessionRevision
from filomesa.domain.value_objects.media_object_key import MediaObjectKey
from filomesa.infrastructure.database.media_models import ChatMessageMediaAssetModel, MediaVariantModel
from filomesa.infrastructure.database.models import ChatMessage as InfraChatMessage
from filomesa.infrastructure.database.repositories.chat_session_settlement import (
    settle_session_runtime_graph_mutation,
)


class ChatMessageDeleteMixin:
    """Descendant traversal and delete operations for ChatMessageRepositoryImpl.

    All row removal here is session-scoped: get_descendant_message_ids carries
    session_id through both CTE arms, and row delete is fail-closed on
    (session_id, id), so a cross-session parent-child row cannot enter or be
    removed by one session's graph command.
    """

    _db: AsyncSession

    async def get_message_by_id(self, message_id: MessageId) -> DomainChatMessage | None:  # pragma: no cover
        """Implemented in concrete repository."""
        raise AppException(ServerErrorCode.INTERNAL_ERROR, "get_message_by_id is not implemented")

    async def get_descendant_message_ids(self, session_id: SessionId, message_id: MessageId) -> list[MessageId]:
        """Get all descendant message IDs within the session scope using CTE.

        Args:
            session_id: The session ID both traversal steps must carry
            message_id: The parent message ID to get descendants for

        Returns:
            List of descendant message IDs (excluding the parent message itself)
        """
        # Recursive CTE to get all descendants, both arms scoped to session_id so
        # a cross-session parent-child row cannot enter the traversal.
        # Base case: direct children of the message
        base_case = select(InfraChatMessage.id).where(
            InfraChatMessage.session_id == session_id,
            InfraChatMessage.parent_chat_message_id == message_id,
        )

        # Create recursive CTE
        cte = base_case.cte(name="descendants", recursive=True)

        # Recursive case: children of children
        recursive_case = select(InfraChatMessage.id).where(
            InfraChatMessage.session_id == session_id,
            InfraChatMessage.parent_chat_message_id == cte.c.id,
        )

        # Union base and recursive cases
        cte = cte.union_all(recursive_case)

        # Final query to get all descendant IDs
        stmt = select(cte.c.id)
        result = await self._db.execute(stmt)
        # lint: primitive-type-exempt - transport boundary representation
        descendant_ids = result.scalars().all()

        return list(descendant_ids)

    async def _get_descendant_message_ids_for_roots(
        self,
        session_id: SessionId,
        root_ids: tuple[MessageId, ...],
    ) -> dict[MessageId, list[MessageId]]:
        """Get each root's descendants with one session-scoped recursive query."""
        if not root_ids:
            return {}

        message_id_column = cast(ColumnElement[uuid.UUID], InfraChatMessage.id)
        parent_id_column = cast(ColumnElement[uuid.UUID | None], InfraChatMessage.parent_chat_message_id)
        base_case = select(
            message_id_column.label("id"),
            parent_id_column.label("root_id"),
        ).where(
            InfraChatMessage.session_id == session_id,
            parent_id_column.in_(root_ids),
        )
        cte = base_case.cte(name="descendants", recursive=True)
        recursive_case = select(InfraChatMessage.id, cte.c.root_id).where(
            InfraChatMessage.session_id == session_id,
            InfraChatMessage.parent_chat_message_id == cte.c.id,
        )
        cte = cte.union_all(recursive_case)

        result = await self._db.execute(select(cte.c.root_id, cte.c.id))
        descendants_by_root: dict[MessageId, list[MessageId]] = {root_id: [] for root_id in root_ids}
        for root_id, descendant_id in result.all():
            descendants_by_root[root_id].append(descendant_id)
        return descendants_by_root

    async def remove_session_message(self, session_id: SessionId, message_id: MessageId) -> bool:
        """Remove a message from a chat session (aggregate root operation).

        This method performs cascade deletion - it deletes the specified message
        and all its descendant messages in the message tree.

        Args:
            session_id: The session ID that the message belongs to
            message_id: The ID of the message to delete

        Returns:
            True if deletion was successful, False otherwise
        """
        # Import here to avoid circular dependency
        from filomesa.infrastructure.database.repositories.chat_session import (
            ChatSessionRepositoryImpl,
        )

        # Verify session exists
        session_repo = ChatSessionRepositoryImpl(self._db)
        session = await session_repo.get_session_by_id(session_id)
        if session is None:
            return False

        # Get message and verify it belongs to this session
        message = await self.get_message_by_id(message_id)
        if message is None or message.session_id != session_id:
            return False

        # Convert message_id to UUID if needed
        # NOTE: get_message_by_id already validates UUID format above,
        # so this conversion should always succeed. If it fails, it indicates a bug.
        try:
            message_id_uuid = uuid.UUID(str(message_id))
        except (ValueError, AttributeError, TypeError) as e:  # pragma: no cover
            msg = f"Unreachable: message_id should be valid UUID after get_message_by_id check: {e}"
            raise AppException(ServerErrorCode.INTERNAL_ERROR, msg) from e

        # Get all descendant message IDs
        # lint: primitive-type-exempt - transport boundary representation
        descendant_ids = await self.get_descendant_message_ids(session_id, message_id_uuid)

        # One statement removes the whole subtree; the self-referential FK is ON DELETE SET NULL,
        # so row order inside the statement does not matter.
        return await self._delete_messages_in_session(session_id, (*descendant_ids, message_id_uuid))

    async def remove_session_messages(
        self,
        session_id: SessionId,
        message_ids: tuple[MessageId, ...],
    ) -> DeletedMessageGraph:
        """Remove multiple messages and their descendants from a chat session as one graph mutation.

        Callers must verify every id exists and belongs to the session (e.g. via
        ChatMessageByIdQueryRepositoryInterface.get_message_in_session) before calling this,
        the same precondition the single-message delete path already requires of its usecase.
        """
        requested_uuids = tuple(uuid.UUID(str(message_id)) for message_id in message_ids)
        requested_set = set(requested_uuids)

        # Union descendants across all requested roots, excluding ids that are requested themselves.
        # lint: primitive-type-exempt - transport boundary representation
        descendant_delete_ids: list[uuid.UUID] = []
        seen: set[uuid.UUID] = set()
        descendants_by_root = await self._get_descendant_message_ids_for_roots(session_id, requested_uuids)
        for root_id in requested_uuids:
            # lint: primitive-type-exempt - transport boundary representation
            descendant_ids = descendants_by_root[root_id]
            for desc_id in reversed(descendant_ids):
                if desc_id not in requested_set and desc_id not in seen:
                    seen.add(desc_id)
                    descendant_delete_ids.append(desc_id)

        media_keys = await self._find_media_keys_for_messages((*requested_uuids, *descendant_delete_ids))
        if not await self._delete_messages_in_session(session_id, (*descendant_delete_ids, *requested_uuids)):
            raise AppException(ChatErrorCode.MESSAGE_DELETE_FAILED)

        return DeletedMessageGraph(
            root_message_ids=requested_uuids,
            descendant_message_ids=tuple(descendant_delete_ids),
            media_keys=media_keys,
        )

    async def _find_media_keys_for_messages(self, message_ids: tuple[MessageId, ...]) -> tuple[MediaObjectKey, ...]:
        """Capture variant keys before message-cascade deletion removes their links."""
        if not message_ids:
            return ()
        statement: Any = (
            select(MediaVariantModel.storage_key)
            .select_from(ChatMessageMediaAssetModel)
            .join(
                MediaVariantModel,
                cast(Any, MediaVariantModel.media_asset_id) == cast(Any, ChatMessageMediaAssetModel.media_asset_id),
            )
            .where(cast(Any, ChatMessageMediaAssetModel.chat_message_id).in_(message_ids))
        )
        result = await self._db.execute(statement)
        keys: list[MediaObjectKey] = []
        for storage_key in result.scalars().all():
            key = MediaObjectKey.parse(storage_key)
            if key not in keys:
                keys.append(key)
        return tuple(keys)

    async def remove_settled_session_message_graph(
        self,
        session_id: SessionId,
        message_ids: tuple[MessageId, ...],
        expected_revision: SessionRevision,
        next_revision: SessionRevision,
        selection: SettledGraphSelection,
    ) -> DeletedMessageGraph:
        """Persist a valid post-selection before deleting any graph row."""
        await settle_session_runtime_graph_mutation(
            self._db,
            session_id=session_id,
            expected_revision=expected_revision,
            next_revision=next_revision,
            selection=selection,
        )
        return await self.remove_session_messages(session_id, message_ids)

    async def _delete_messages_in_session(self, session_id: SessionId, message_ids: tuple[MessageId, ...]) -> bool:
        """Delete messages with one statement, fail-closed on (session_id, id).

        Returns True only when every distinct requested id was deleted, so a row from another
        session (or an already-removed row) makes the caller fail instead of partially succeeding.
        """
        try:
            # lint: primitive-type-exempt - transport boundary representation
            distinct_message_ids = tuple(dict.fromkeys(uuid.UUID(str(message_id)) for message_id in message_ids))
        except ValueError, AttributeError, TypeError:
            return False
        if not distinct_message_ids:
            return True
        statement = (
            delete(InfraChatMessage)
            .where(
                cast(ColumnElement[uuid.UUID], InfraChatMessage.id).in_(distinct_message_ids),
                cast(ColumnElement[uuid.UUID], InfraChatMessage.session_id) == session_id,
            )
            .returning(cast(ColumnElement[uuid.UUID], InfraChatMessage.id))
            .execution_options(synchronize_session="fetch")
        )
        result = await self._db.execute(statement)
        return len(result.scalars().all()) == len(distinct_message_ids)
