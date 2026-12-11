"""Runtime selection commands for chat session repository."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.value_objects.chat_session import ChatSession as DomainChatSession
from filomesa.domain.value_objects.identifiers import ActionId, MessageId, SessionId, SessionRevision, UserId
from filomesa.infrastructure.database.repositories.chat_session_helpers import (
    bump_session_activity_for_durable_action,
    convert_session_to_domain_entity,
)
from filomesa.infrastructure.database.repositories.chat_session_settlement import (
    initialize_session_runtime_selection,
    settle_session_runtime_leaf,
)


class ChatSessionRuntimeSelectionMixin:
    _db: AsyncSession

    async def initialize_session_runtime_selection(
        self,
        session_id: SessionId,
        selected_message_id: MessageId,
    ) -> None:
        """Set the initial settled runtime selection for a newly created session."""
        await initialize_session_runtime_selection(
            self._db,
            session_id=session_id,
            selected_message_id=selected_message_id,
        )

    async def settle_session_runtime_leaf(
        self,
        session_id: SessionId,
        expected_revision: SessionRevision,
        next_revision: SessionRevision,
        selected_message_id: MessageId,
    ) -> None:
        """Advance settled runtime history after a non-durable message graph save."""
        await settle_session_runtime_leaf(
            self._db,
            session_id=session_id,
            expected_revision=expected_revision,
            next_revision=next_revision,
            selected_message_id=selected_message_id,
        )

    async def bump_session_revision_for_durable_action(
        self,
        user_id: UserId,
        session_id: SessionId,
        expected_revision: SessionRevision,
        action_id: ActionId,
    ) -> DomainChatSession | None:
        """Bump session revision for a matching active durable action."""
        infra_session = await bump_session_activity_for_durable_action(
            self._db,
            user_id=user_id,
            session_id=session_id,
            expected_revision=expected_revision,
            action_id=action_id,
        )
        return convert_session_to_domain_entity(infra_session) if infra_session else None
