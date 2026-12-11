from typing import Any, cast

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement
from sqlmodel import asc, desc, func, select

from filomesa.domain.repositories.chat_session_command import (
    ChatSessionCommandRepositoryInterface,
)
from filomesa.domain.repositories.chat_session_list_query import (
    ChatSessionListQueryRepositoryInterface,
)
from filomesa.domain.repositories.chat_session_query import (
    ChatSessionQueryRepositoryInterface,
)
from filomesa.domain.repositories.chat_session_retention_query import (
    ChatSessionRetentionQueryRepositoryInterface,
)
from filomesa.domain.value_objects.chat_session import ChatSession as DomainChatSession
from filomesa.domain.value_objects.chat_session import ChatSessionMetadata, ChatSessionSort
from filomesa.domain.value_objects.identifiers import (
    ChatImportSourceHash,
    SessionId,
    SessionRevision,
    UserId,
    WireModelId,
)
from filomesa.infrastructure.database.models import ChatMessage as InfraChatMessage
from filomesa.infrastructure.database.models import ChatSession as InfraChatSession
from filomesa.infrastructure.database.repositories._json_keys import (
    GENERATION_REQUEST_MODEL_KEY,
)
from filomesa.infrastructure.database.repositories.chat_session_filters import ChatSessionFilterMixin
from filomesa.infrastructure.database.repositories.chat_session_helpers import (
    bump_session_activity_for_user,
    claim_session_delete_for_user,
    convert_session_to_domain_entity,
    delete_session_messages_and_history,
    extract_models,
    lock_session_runtime_delete_cascade,
    update_session_snapshot_for_user,
)
from filomesa.infrastructure.database.repositories.chat_session_preview import ChatSessionPreviewMixin
from filomesa.infrastructure.database.repositories.chat_session_retention import (
    ChatSessionRetentionMixin,
)
from filomesa.infrastructure.database.repositories.chat_session_runtime_selection import (
    ChatSessionRuntimeSelectionMixin,
)
from filomesa.infrastructure.database.repositories.chat_session_settlement import (
    advance_settled_session_revision,
    initialize_session_settlement,
)
from filomesa.infrastructure.database.repositories.chat_session_usage import ChatSessionUsageMixin


class ChatSessionRepositoryImpl(
    ChatSessionRuntimeSelectionMixin,
    ChatSessionRetentionMixin,
    ChatSessionPreviewMixin,
    ChatSessionFilterMixin,
    ChatSessionUsageMixin,
    ChatSessionQueryRepositoryInterface,
    ChatSessionListQueryRepositoryInterface,
    ChatSessionCommandRepositoryInterface,
    ChatSessionRetentionQueryRepositoryInterface,
):
    """ChatSession aggregate root repository implementation."""

    def __init__(self, db_session: AsyncSession):
        self._db = db_session

    async def get_session_by_id(self, session_id: SessionId) -> DomainChatSession | None:
        stmt = select(InfraChatSession).where(InfraChatSession.id == session_id)
        result = await self._db.execute(stmt)
        infra_session = result.scalar_one_or_none()

        return convert_session_to_domain_entity(infra_session) if infra_session else None

    async def get_session_by_id_for_user(self, user_id: UserId, session_id: SessionId) -> DomainChatSession | None:
        """Get chat session by ID scoped to its owner."""
        stmt = select(InfraChatSession).where(
            InfraChatSession.id == session_id,
            InfraChatSession.user_id == user_id,
        )
        result = await self._db.execute(stmt)
        infra_session = result.scalar_one_or_none()

        return convert_session_to_domain_entity(infra_session) if infra_session else None

    async def get_session_by_import_source_hash_for_user(
        self, user_id: UserId, import_source_hash: ChatImportSourceHash
    ) -> DomainChatSession | None:
        """Get an owner-scoped chat session previously imported from the same source, if any."""
        stmt = select(InfraChatSession).where(
            InfraChatSession.user_id == user_id,
            InfraChatSession.import_source_hash == import_source_hash,
        )
        result = await self._db.execute(stmt)
        infra_session = result.scalars().first()

        return convert_session_to_domain_entity(infra_session) if infra_session else None

    async def list_user_sessions(
        self,
        user_id: UserId,
        offset: int,
        limit: int,
        title_query: str | None = None,
        model_id: WireModelId | None = None,
        sort: ChatSessionSort = ChatSessionSort.LAST_ACTIVITY_DESC,
    ) -> list[DomainChatSession]:
        """List chat sessions for a specific user."""
        session_id_column = cast(ColumnElement[Any], InfraChatMessage.session_id)
        message_id_column = cast(ColumnElement[Any], InfraChatMessage.id)
        request_column = cast(ColumnElement[Any], InfraChatMessage.generation_request)
        session_pk_column = cast(ColumnElement[Any], InfraChatSession.id)
        model_column = request_column[GENERATION_REQUEST_MODEL_KEY].as_string()

        message_stats_subquery = (
            select(
                session_id_column.label("session_id"),
                func.count(message_id_column).label("message_count"),
                func.aggregate_strings(model_column, ",").label("models_concat"),
            )
            .group_by(session_id_column)
            .subquery()
        )

        stmt = select(
            InfraChatSession,
            message_stats_subquery.c.message_count,
            message_stats_subquery.c.models_concat,
        ).outerjoin(message_stats_subquery, session_pk_column == message_stats_subquery.c.session_id)
        stmt = self._apply_session_filters(stmt, user_id, title_query, model_id, model_column)
        title_column = func.lower(func.coalesce(InfraChatSession.title, ""))
        if sort == ChatSessionSort.LAST_ACTIVITY_ASC:
            stmt = stmt.order_by(asc(InfraChatSession.last_activity), asc(session_pk_column))
        elif sort == ChatSessionSort.CREATED_AT_DESC:
            stmt = stmt.order_by(desc(InfraChatSession.created_at), asc(session_pk_column))
        elif sort == ChatSessionSort.CREATED_AT_ASC:
            stmt = stmt.order_by(asc(InfraChatSession.created_at), asc(session_pk_column))
        elif sort == ChatSessionSort.TITLE_ASC:
            stmt = stmt.order_by(asc(title_column), desc(InfraChatSession.last_activity), asc(session_pk_column))
        elif sort == ChatSessionSort.TITLE_DESC:
            stmt = stmt.order_by(desc(title_column), desc(InfraChatSession.last_activity), asc(session_pk_column))
        else:
            stmt = stmt.order_by(desc(InfraChatSession.last_activity), asc(session_pk_column))
        stmt = stmt.offset(offset).limit(limit)

        result = await self._db.execute(stmt)
        rows = result.all()

        previews = await self._load_previews([row[0].id for row in rows if row[0].id is not None])

        sessions: list[DomainChatSession] = []
        for row in rows:
            infra_session: InfraChatSession = row[0]
            message_count = row.message_count or 0
            models_used = extract_models(row.models_concat)

            base_session = convert_session_to_domain_entity(infra_session)
            metadata = ChatSessionMetadata(
                message_count=message_count,
                models_used=models_used,
            )

            enriched_session = DomainChatSession(
                id=base_session.id,
                user_id=base_session.user_id,
                title=base_session.title,
                created_at=base_session.created_at,
                last_activity=base_session.last_activity,
                revision=base_session.revision,
                metadata=metadata,
                preview=previews.get(base_session.id),
            )
            sessions.append(enriched_session)

        return sessions

    def _convert_session_to_domain_entity(self, infra_session: InfraChatSession) -> DomainChatSession:
        return convert_session_to_domain_entity(infra_session)

    async def create_session(self, session: DomainChatSession) -> DomainChatSession:
        """Create a new chat session."""
        # Convert metadata to dict with datetime fields as ISO strings for JSON serialization
        session_metadata_dict = None
        if session.metadata:
            session_metadata_dict = session.metadata.model_dump(mode="json")

        infra_session = InfraChatSession(
            id=session.id,
            user_id=session.user_id,
            title=session.title,
            created_at=session.created_at,
            last_activity=session.last_activity,
            revision=session.revision,
            session_metadata=session_metadata_dict,
            import_source_hash=session.import_source_hash,
        )

        self._db.add(infra_session)
        await initialize_session_settlement(self._db, session)
        domain_session = convert_session_to_domain_entity(infra_session)
        return domain_session

    async def update_session(self, session: DomainChatSession) -> DomainChatSession:
        """Update chat session information."""
        stmt = select(InfraChatSession).where(InfraChatSession.id == session.id)
        result = await self._db.execute(stmt)
        infra_session = result.scalar_one_or_none()

        if not infra_session:
            raise ValueError(f"Session with ID {session.id} not found")

        # Convert metadata to dict with datetime fields as ISO strings for JSON serialization
        session_metadata_dict = None
        if session.metadata:
            session_metadata_dict = session.metadata.model_dump(mode="json")

        infra_session.title = session.title
        infra_session.last_activity = session.last_activity
        infra_session.session_metadata = session_metadata_dict

        domain_session = convert_session_to_domain_entity(infra_session)
        return domain_session

    async def update_session_for_user(
        self,
        session: DomainChatSession,
        user_id: UserId,
        expected_revision: SessionRevision,
    ) -> DomainChatSession | None:
        """Update a session only when owner and revision both match."""
        session_metadata_dict = None
        if session.metadata:
            session_metadata_dict = session.metadata.model_dump(mode="json")

        infra_session = await update_session_snapshot_for_user(
            self._db,
            user_id=user_id,
            session_id=session.id,
            expected_revision=expected_revision,
            title=session.title,
            last_activity=session.last_activity,
            session_metadata=session_metadata_dict,
        )
        if infra_session is not None:
            await advance_settled_session_revision(
                self._db,
                session_id=session.id,
                expected_revision=expected_revision,
                next_revision=infra_session.revision,
            )
        return convert_session_to_domain_entity(infra_session) if infra_session else None

    async def delete_session(self, session_id: SessionId) -> bool:
        """Delete a chat session."""
        stmt = select(InfraChatSession).where(InfraChatSession.id == session_id)
        result = await self._db.execute(stmt)
        infra_session = result.scalar_one_or_none()

        if not infra_session:
            return False

        await delete_session_messages_and_history(self._db, session_id)
        await self._db.delete(infra_session)
        return True

    async def delete_session_for_user(
        self,
        user_id: UserId,
        session_id: SessionId,
        expected_revision: SessionRevision,
    ) -> bool:
        """Delete a session only when owner and revision both match."""
        infra_session = await claim_session_delete_for_user(
            self._db,
            user_id=user_id,
            session_id=session_id,
            expected_revision=expected_revision,
        )
        if infra_session is None:
            return False

        await lock_session_runtime_delete_cascade(self._db, session_id)
        await delete_session_messages_and_history(self._db, session_id)
        await self._db.delete(infra_session)
        return True

    async def bump_session_revision_for_user(
        self,
        user_id: UserId,
        session_id: SessionId,
        expected_revision: SessionRevision,
    ) -> DomainChatSession | None:
        """Bump session revision after a message graph mutation."""
        infra_session = await bump_session_activity_for_user(
            self._db,
            user_id=user_id,
            session_id=session_id,
            expected_revision=expected_revision,
        )
        return convert_session_to_domain_entity(infra_session) if infra_session else None
