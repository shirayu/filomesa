"""Shared setup for real-DB Stop/stream integration races.

These helpers build a claimed durable SEND action against a real Postgres
database so that separate ``RuntimeWriteUnitOfWork`` instances (each opened
from the same ``async_sessionmaker`` but otherwise independent) can simulate
two process instances racing against the same durable state.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from filomesa.domain.value_objects.chat_session import ChatSession, ChatSessionMetadata
from filomesa.domain.value_objects.durable_action_contract import SendActionTarget
from filomesa.domain.value_objects.durable_action_state import DurableActionRecord, NewDurableAction
from filomesa.domain.value_objects.durable_runtime_contract import (
    DurableActionKind,
    RuntimeSelectionKind,
    SettlementEffect,
)
from filomesa.domain.value_objects.identifiers import (
    ActionId,
    ActionOwnerId,
    MessageId,
    RequestCorrelationId,
    SessionId,
    UserId,
)
from filomesa.domain.value_objects.user_role import UserRole
from tests.integration.runtime_write_test_utils import create_runtime_write_uow


async def prepare_claimed_send_action(
    sessions: async_sessionmaker[Any],
    *,
    lease_window: str = "30 seconds",
) -> tuple[NewDurableAction, DurableActionRecord, ActionOwnerId, SessionId, UserId]:
    """Open and claim a SEND durable action so a Stop request can target it.

    ``lease_window`` controls how far in the future the claimed lease deadline
    sits, expressed as a Postgres interval literal. Tests that need the lease
    to already be expirable (e.g. a concurrent expiry race) can pass a very
    short window such as ``"50 milliseconds"``.
    """
    setup = create_runtime_write_uow(sessions)
    async with setup:
        user = await setup.user.create_user(
            username=f"stop_race_{uuid.uuid4().hex[:8]}",
            email=f"stop_race_{uuid.uuid4().hex[:8]}@example.com",
            role=UserRole.USER,
        )
        assert user.id is not None
        now = await setup.durable_action.get_db_now()
        session_id: SessionId = uuid.uuid4()
        await setup.chat_session_command.create_session(
            ChatSession(
                id=session_id,
                user_id=user.id,
                title="stop race",
                created_at=now,
                last_activity=now,
                metadata=ChatSessionMetadata(message_count=0, models_used=None),
            )
        )
        assert setup._session is not None
        await setup._session.execute(
            text("UPDATE chat_sessions SET revision = 2 WHERE id = :session_id"),
            {"session_id": session_id},
        )
        user_message_id: MessageId = uuid.uuid4()
        assistant_message_id: MessageId = uuid.uuid4()
        target = SendActionTarget(
            action_kind=DurableActionKind.SEND,
            user_message_id=user_message_id,
            parent_message_id=None,
            assistant_message_id=assistant_message_id,
        )
        action_id: ActionId = uuid.uuid4()
        request_correlation_id: RequestCorrelationId = uuid.uuid4()
        action = NewDurableAction(
            action_id=action_id,
            request_correlation_id=request_correlation_id,
            session_id=session_id,
            user_id=user.id,
            kind=DurableActionKind.SEND,
            effect=SettlementEffect.HISTORY_BLOCKING,
            target=target,
            target_digest=hashlib.sha256(
                json.dumps(target.model_dump(mode="json"), sort_keys=True, separators=(",", ":")).encode()
            ).hexdigest(),
            assistant_message_id=target.assistant_message_id,
            base_revision=1,
            opened_revision=2,
            fallback_selection_kind=RuntimeSelectionKind.EMPTY,
            fallback_message_id=None,
        )
        opened = await setup.durable_action.open_action(action)
        assert opened is not None
        owner_id: ActionOwnerId = uuid.uuid4()
        claimed = await setup.durable_action.claim_action(action_id=action.action_id, owner_id=owner_id)
        assert claimed is not None
        assert setup._session is not None
        await setup._session.execute(
            text(
                "UPDATE durable_chat_actions "
                f"SET lease_deadline = clock_timestamp() + INTERVAL '{lease_window}' "
                "WHERE id = :action_id"
            ),
            {"action_id": action.action_id},
        )
        await setup.commit()
    assert user.id is not None
    return action, claimed, owner_id, session_id, user.id
