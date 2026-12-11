"""Barrier race coverage for durable action lifecycle deadlines."""

import asyncio
import hashlib
import json
import uuid
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from filomesa.domain.value_objects.chat_session import ChatSession, ChatSessionMetadata
from filomesa.domain.value_objects.durable_action_contract import RegenerateActionTarget
from filomesa.domain.value_objects.durable_action_state import (
    DurableActionRecord,
    NewDurableAction,
    TerminalSettlement,
)
from filomesa.domain.value_objects.durable_runtime_contract import (
    DurableActionKind,
    RuntimeSelectionKind,
    SettlementEffect,
)
from filomesa.domain.value_objects.identifiers import (
    ActionId,
    ActionOwnerId,
)
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.usecase.chat.durable_action_settlement import expire_action_with_fallback
from tests.factories import (
    make_action_fence,
    make_session_revision,
    make_settlement_generation,
)
from tests.integration.runtime_write_test_utils import create_runtime_write_uow


def _terminal_settlement(action_id: ActionId, status: str) -> TerminalSettlement:
    return TerminalSettlement(
        action_id=action_id,
        revision=make_session_revision(2),
        generation=make_settlement_generation(2),
        selection_kind=RuntimeSelectionKind.EMPTY,
        selected_message_id=None,
        result={"status": status},
    )


async def _prepare_claimed_race_action(
    sessions: async_sessionmaker[Any],
) -> tuple[NewDurableAction, DurableActionRecord, ActionOwnerId]:
    setup = create_runtime_write_uow(sessions)
    async with setup:
        user = await setup.user.create_user(
            username=f"lease_race_{uuid.uuid4().hex[:8]}",
            email=f"lease_race_{uuid.uuid4().hex[:8]}@example.com",
            role=UserRole.USER,
        )
        assert user.id is not None
        now = await setup.durable_action.get_db_now()
        session_id = uuid.uuid4()
        await setup.chat_session_command.create_session(
            ChatSession(
                id=session_id,
                user_id=user.id,
                title="lease race",
                created_at=now,
                last_activity=now,
                metadata=ChatSessionMetadata(message_count=0, models_used=None),
            )
        )
        target = RegenerateActionTarget(
            action_kind=DurableActionKind.REGENERATE,
            source_assistant_message_id=uuid.uuid4(),
            parent_user_message_id=uuid.uuid4(),
            assistant_message_id=uuid.uuid4(),
        )
        action = NewDurableAction(
            action_id=uuid.uuid4(),
            request_correlation_id=uuid.uuid4(),
            session_id=session_id,
            user_id=user.id,
            kind=DurableActionKind.REGENERATE,
            effect=SettlementEffect.TREE_STABLE,
            target=target,
            target_digest=hashlib.sha256(
                json.dumps(target.model_dump(mode="json"), sort_keys=True, separators=(",", ":")).encode()
            ).hexdigest(),
            assistant_message_id=target.assistant_message_id,
            base_revision=1,
            opened_revision=1,
            fallback_selection_kind=RuntimeSelectionKind.EMPTY,
            fallback_message_id=None,
        )
        opened = await setup.durable_action.open_action(action)
        assert opened is not None
        owner_id = uuid.uuid4()
        claimed = await setup.durable_action.claim_action(action_id=action.action_id, owner_id=owner_id)
        assert claimed is not None
        assert setup._session is not None
        await setup._session.execute(
            text(
                "UPDATE durable_chat_actions "
                "SET lease_deadline = clock_timestamp() + INTERVAL '50 milliseconds' "
                "WHERE id = :action_id"
            ),
            {"action_id": action.action_id},
        )
        await setup.commit()
    return action, claimed, owner_id


@pytest.mark.asyncio
async def test_expiry_wins_renew_db_clock_barrier_race(
    integration_database_url: str,
) -> None:
    engine = create_async_engine(integration_database_url)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    action, claimed_action, owner_id = await _prepare_claimed_race_action(sessions)
    barrier = asyncio.Barrier(2)

    async def renew() -> bool:
        uow = create_runtime_write_uow(sessions)
        async with uow:
            await barrier.wait()
            await asyncio.sleep(0.1)  # lint: allow-real-sleep - stagger renew in the real DB lease window
            renewed = await uow.durable_action.renew_action(
                action_id=action.action_id,
                owner_id=owner_id,
                fence=make_action_fence(1),
            )
            await uow.commit()
            return renewed

    async def expire() -> bool:
        await barrier.wait()
        await asyncio.sleep(0.1)  # lint: allow-real-sleep - stagger expiry in the real DB lease window
        await expire_action_with_fallback(
            uow=create_runtime_write_uow(sessions),
            action=claimed_action,
            result={"status": "renew-expired"},
        )
        return True

    try:
        renewed, expired = await asyncio.gather(renew(), expire())
    finally:
        await engine.dispose()

    assert not renewed
    assert expired


@pytest.mark.asyncio
async def test_expiry_wins_terminalize_db_clock_barrier_race(
    integration_database_url: str,
) -> None:
    engine = create_async_engine(integration_database_url)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    action, _, owner_id = await _prepare_claimed_race_action(sessions)
    barrier = asyncio.Barrier(2)
    terminal = _terminal_settlement(action.action_id, "terminalize-expired")

    async def terminalize() -> bool:
        uow = create_runtime_write_uow(sessions)
        async with uow:
            await barrier.wait()
            await asyncio.sleep(0.1)  # lint: allow-real-sleep - stagger terminalize in the real DB lease window
            terminalized = await uow.durable_action.terminalize_action(
                action_id=action.action_id,
                owner_id=owner_id,
                fence=make_action_fence(1),
                opened_revision=make_session_revision(1),
                settlement=_terminal_settlement(action.action_id, "terminalized"),
            )
            await uow.commit()
            return terminalized

    async def expire() -> bool:
        uow = create_runtime_write_uow(sessions)
        async with uow:
            await barrier.wait()
            await asyncio.sleep(0.1)  # lint: allow-real-sleep - stagger expiry in the real DB lease window
            expired = await uow.durable_action.expire_action(
                action_id=action.action_id,
                settlement=terminal,
            )
            await uow.commit()
            return expired

    try:
        terminalized, expired = await asyncio.gather(terminalize(), expire())
    finally:
        await engine.dispose()

    assert not terminalized
    assert expired
