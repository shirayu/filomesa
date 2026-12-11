"""Integration coverage for durable action repository race predicates."""

import asyncio
import hashlib
import json
import uuid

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
    DurableActionState,
    RuntimeSelectionKind,
    SettlementEffect,
)
from filomesa.domain.value_objects.identifiers import SessionId, UserId
from filomesa.domain.value_objects.user_role import UserRole
from tests.factories import (
    make_session_revision,
    make_settlement_generation,
)
from tests.integration.runtime_write_test_utils import create_runtime_write_uow


def _tree_stable_action(*, session_id: SessionId, user_id: UserId) -> NewDurableAction:
    target = RegenerateActionTarget(
        action_kind=DurableActionKind.REGENERATE,
        source_assistant_message_id=uuid.uuid4(),
        parent_user_message_id=uuid.uuid4(),
        assistant_message_id=uuid.uuid4(),
    )
    return NewDurableAction(
        action_id=uuid.uuid4(),
        request_correlation_id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        kind=DurableActionKind.REGENERATE,
        effect=SettlementEffect.TREE_STABLE,
        target=target,
        target_digest=hashlib.sha256(
            json.dumps(target.model_dump(mode="json"), sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest(),
        assistant_message_id=target.assistant_message_id,
        base_revision=make_session_revision(1),
        opened_revision=make_session_revision(1),
        fallback_selection_kind=RuntimeSelectionKind.EMPTY,
        fallback_message_id=None,
    )


@pytest.mark.asyncio
async def test_expiry_wins_db_clock_barrier_race(
    integration_database_url: str,
) -> None:
    """A claim contender cannot win once the DB-owned deadline has elapsed."""
    engine = create_async_engine(integration_database_url)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    setup = create_runtime_write_uow(sessions)
    async with setup:
        user = await setup.user.create_user(
            username=f"deadline_{uuid.uuid4().hex[:8]}",
            email=f"deadline_{uuid.uuid4().hex[:8]}@example.com",
            role=UserRole.USER,
        )
        assert user.id is not None
        now = await setup.durable_action.get_db_now()
        session_id = uuid.uuid4()
        await setup.chat_session_command.create_session(
            ChatSession(
                id=session_id,
                user_id=user.id,
                title="deadline race",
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
        assert setup._session is not None
        await setup._session.execute(
            text(
                "UPDATE durable_chat_actions "
                "SET claim_deadline = CURRENT_TIMESTAMP + INTERVAL '50 milliseconds' "
                "WHERE id = :action_id"
            ),
            {"action_id": action.action_id},
        )
        persisted = await setup.durable_action.get_action(action.action_id)
        assert persisted is not None
        assert await setup.durable_action.get_db_now() < persisted.claim_deadline
        await setup.commit()

    barrier = asyncio.Barrier(2)
    terminal = TerminalSettlement(
        action_id=action.action_id,
        revision=make_session_revision(2),
        generation=make_settlement_generation(2),
        selection_kind=RuntimeSelectionKind.EMPTY,
        selected_message_id=None,
        result={"status": "expired"},
    )

    async def claim() -> DurableActionRecord | None:
        uow = create_runtime_write_uow(sessions)
        async with uow:
            await barrier.wait()
            await asyncio.sleep(0.1)  # lint: allow-real-sleep - stagger claim in the real DB deadline window
            claimed = await uow.durable_action.claim_action(
                action_id=action.action_id,
                owner_id=uuid.uuid4(),
            )
            await uow.commit()
            return claimed

    async def expire() -> bool:
        uow = create_runtime_write_uow(sessions)
        async with uow:
            await barrier.wait()
            await asyncio.sleep(0.1)  # lint: allow-real-sleep - stagger expiry in the real DB deadline window
            expired = await uow.durable_action.expire_action(
                action_id=action.action_id,
                settlement=terminal,
            )
            await uow.commit()
            return expired

    try:
        claimed, expired = await asyncio.gather(claim(), expire())
    finally:
        await engine.dispose()

    assert claimed is None
    assert expired
    verify = create_runtime_write_uow(sessions)
    async with verify:
        persisted = await verify.durable_action.get_action(action.action_id)
    assert persisted is not None and persisted.state == DurableActionState.EXPIRED


@pytest.mark.asyncio
async def test_concurrent_open_claim_has_one_provider_authority_winner(
    integration_database_url: str,
) -> None:
    engine = create_async_engine(integration_database_url)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    setup = create_runtime_write_uow(sessions)
    async with setup:
        user = await setup.user.create_user(
            username=f"single_active_{uuid.uuid4().hex[:8]}",
            email=f"single_active_{uuid.uuid4().hex[:8]}@example.com",
            role=UserRole.USER,
        )
        assert user.id is not None
        now = await setup.durable_action.get_db_now()
        session_id = uuid.uuid4()
        await setup.chat_session_command.create_session(
            ChatSession(
                id=session_id,
                user_id=user.id,
                title="single active race",
                created_at=now,
                last_activity=now,
                metadata=ChatSessionMetadata(message_count=0, models_used=None),
            )
        )
        await setup.commit()

    barrier = asyncio.Barrier(2)
    contenders = [_tree_stable_action(session_id=session_id, user_id=user.id) for _ in range(2)]

    async def open_and_claim(action: NewDurableAction) -> DurableActionRecord | None:
        uow = create_runtime_write_uow(sessions)
        async with uow:
            await barrier.wait()
            opened = await uow.durable_action.open_action(action)
            if opened is None:
                await uow.commit()
                return None
            claimed = await uow.durable_action.claim_action(
                action_id=opened.action_id,
                owner_id=uuid.uuid4(),
            )
            await uow.commit()
            return claimed

    try:
        results = await asyncio.gather(*(open_and_claim(action) for action in contenders))
        verify = create_runtime_write_uow(sessions)
        async with verify:
            active = await verify.durable_action.get_active_action(session_id)
            session = await verify.chat_session_query.get_session_by_id(session_id)
    finally:
        await engine.dispose()

    winners = [result for result in results if result is not None]
    assert len(winners) == 1
    assert winners[0].state == DurableActionState.CLAIMED
    assert winners[0].fence == 1
    assert active == winners[0]
    assert session is not None
    assert session.revision == 1
