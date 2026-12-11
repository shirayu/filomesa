"""Integration coverage for durable action lifecycle predicates."""

import hashlib
import json
import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from filomesa.domain.repositories.unit_of_work import UnitOfWorkInterface
from filomesa.domain.value_objects.durable_action_contract import (
    ACTION_EFFECT_BY_KIND,
    ContinueActionTarget,
    DurableActionTarget,
    EditSubmitActionTarget,
    RegenerateActionTarget,
    ResendActionTarget,
    SendActionTarget,
)
from filomesa.domain.value_objects.durable_action_state import (
    DURABLE_ACTION_CLAIM_WINDOW,
    DurableActionCorrelation,
    DurableActionRecord,
    NewDurableAction,
    TerminalSettlement,
)
from filomesa.domain.value_objects.durable_runtime_contract import (
    DurableActionKind,
    DurableActionState,
    RuntimeHistoryStatus,
    RuntimeSelectionKind,
    SettlementEffect,
)
from filomesa.domain.value_objects.identifiers import (
    MessageId,
    RequestCorrelationId,
    SessionId,
    SessionRevision,
    UserId,
)
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.infrastructure.database.chat_models import ChatMessage
from filomesa.infrastructure.database.repositories.chat_message import ChatMessageRepositoryImpl
from filomesa.infrastructure.database.repositories.chat_session import ChatSessionRepositoryImpl
from filomesa.infrastructure.database.repositories.durable_action import DurableActionRepositoryImpl
from filomesa.usecase.chat.durable_action_admission import admit_durable_action
from tests.durable_action_proof_matrix import ALL_DURABLE_ACTION_KINDS
from tests.factories import (
    make_action_fence,
    make_session_revision,
    make_settlement_generation,
    make_typed_double,
    make_write_epoch_id,
)
from tests.integration.conftest import build_test_message, build_test_session, create_test_user


def _make_db_admission_uow(db_session: AsyncSession) -> UnitOfWorkInterface:
    durable_action = DurableActionRepositoryImpl(db_session)
    message_repo = ChatMessageRepositoryImpl(db_session)
    return make_typed_double(
        UnitOfWorkInterface,
        durable_action=durable_action,
        chat_message_by_id_query=message_repo,
        chat_message_list=message_repo,
    )


async def _create_session(db_session: AsyncSession, user_id: UserId, now: datetime) -> SessionId:
    session_id: SessionId = uuid.uuid4()
    await ChatSessionRepositoryImpl(db_session).create_session(
        build_test_session(
            session_id,
            user_id,
            title="durable action proof",
            created_at=now,
            last_activity=now,
        )
    )
    return session_id


async def _set_session_revision(
    db_session: AsyncSession,
    *,
    session_id: SessionId,
    revision: SessionRevision,
) -> None:
    await db_session.execute(
        text("UPDATE chat_sessions SET revision = :revision WHERE id = :session_id"),
        {"session_id": session_id, "revision": revision},
    )


async def _add_message(
    db_session: AsyncSession,
    *,
    session_id: SessionId,
    user_id: UserId,
    role: MessageRole,
    parent_id: MessageId | None,
    now: datetime,
) -> MessageId:
    message_id: MessageId = uuid.uuid4()
    message = build_test_message(
        message_id,
        session_id,
        user_id,
        role=role,
        content=role.value,
        created_at=now,
    )
    message.parent_chat_message_id = parent_id
    await ChatMessageRepositoryImpl(db_session).add_session_message(session_id, message)
    return message_id


async def _target_for_kind(
    db_session: AsyncSession,
    *,
    kind: DurableActionKind,
    session_id: SessionId,
    user_id: UserId,
    now: datetime,
) -> tuple[DurableActionTarget, MessageId]:
    root = await _add_message(
        db_session, session_id=session_id, user_id=user_id, role=MessageRole.USER, parent_id=None, now=now
    )
    parent = await _add_message(
        db_session, session_id=session_id, user_id=user_id, role=MessageRole.ASSISTANT, parent_id=root, now=now
    )
    source_user = await _add_message(
        db_session, session_id=session_id, user_id=user_id, role=MessageRole.USER, parent_id=parent, now=now
    )
    source_assistant = await _add_message(
        db_session,
        session_id=session_id,
        user_id=user_id,
        role=MessageRole.ASSISTANT,
        parent_id=source_user,
        now=now,
    )
    new_user = await _add_message(
        db_session, session_id=session_id, user_id=user_id, role=MessageRole.USER, parent_id=parent, now=now
    )
    new_assistant: MessageId = uuid.uuid4()
    if kind is DurableActionKind.SEND:
        return (
            SendActionTarget(
                action_kind=kind,
                user_message_id=new_user,
                parent_message_id=parent,
                assistant_message_id=new_assistant,
            ),
            new_user,
        )
    if kind is DurableActionKind.EDIT_SUBMIT:
        return (
            EditSubmitActionTarget(
                action_kind=kind,
                source_user_message_id=source_user,
                edited_user_message_id=new_user,
                parent_message_id=parent,
                assistant_message_id=new_assistant,
            ),
            new_user,
        )
    if kind is DurableActionKind.RESEND:
        return (
            ResendActionTarget(
                action_kind=kind,
                source_user_message_id=source_user,
                resent_user_message_id=new_user,
                parent_message_id=parent,
                assistant_message_id=new_assistant,
            ),
            new_user,
        )
    if kind is DurableActionKind.REGENERATE:
        return (
            RegenerateActionTarget(
                action_kind=kind,
                source_assistant_message_id=source_assistant,
                parent_user_message_id=source_user,
                assistant_message_id=new_assistant,
            ),
            source_assistant,
        )
    return (
        ContinueActionTarget(
            action_kind=kind,
            source_assistant_message_id=source_assistant,
            parent_message_id=source_user,
            assistant_message_id=new_assistant,
            delete_source=False,
        ),
        source_assistant,
    )


def _expected_opened_revision(kind: DurableActionKind) -> SessionRevision:
    if ACTION_EFFECT_BY_KIND[kind] == SettlementEffect.HISTORY_BLOCKING:
        return make_session_revision(2)
    return make_session_revision(1)


def _assert_owned_binding_fields(
    record: DurableActionRecord,
    *,
    action_id: MessageId,
    request_correlation_id: RequestCorrelationId,
    session_id: SessionId,
    user_id: UserId,
    target: DurableActionTarget,
    fallback_message_id: MessageId,
) -> None:
    expected_target_digest = hashlib.sha256(
        json.dumps(target.model_dump(mode="json"), sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    assert record.action_id == action_id
    assert record.request_correlation_id == request_correlation_id
    assert record.session_id == session_id
    assert record.user_id == user_id
    assert record.kind == target.action_kind
    assert record.effect == ACTION_EFFECT_BY_KIND[target.action_kind]
    assert record.target == target
    assert record.target_digest == expected_target_digest
    assert record.assistant_message_id == target.assistant_message_id
    assert record.base_revision == 1
    assert record.opened_revision == _expected_opened_revision(target.action_kind)
    assert record.fallback_selection_kind == RuntimeSelectionKind.SELECTED_LEAF
    assert record.fallback_message_id == fallback_message_id


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ALL_DURABLE_ACTION_KINDS)
async def test_all_action_kinds_admit_and_round_trip_owned_binding_fields(
    db_session: AsyncSession, kind: DurableActionKind
) -> None:
    now = datetime.now(UTC)
    user_id = await create_test_user(db_session)
    session_id = await _create_session(db_session, user_id, now)
    target, fallback_message_id = await _target_for_kind(
        db_session,
        kind=kind,
        session_id=session_id,
        user_id=user_id,
        now=now,
    )
    await db_session.flush()
    await _set_session_revision(db_session, session_id=session_id, revision=_expected_opened_revision(kind))
    action_id: MessageId = uuid.uuid4()
    request_correlation_id: RequestCorrelationId = uuid.uuid4()

    admission = await admit_durable_action(
        uow=_make_db_admission_uow(db_session),
        action_id=action_id,
        request_correlation_id=request_correlation_id,
        session_id=session_id,
        user_id=user_id,
        target=target,
        base_revision=make_session_revision(1),
        opened_revision=_expected_opened_revision(kind),
        fallback_selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
        fallback_message_id=fallback_message_id,
    )
    repository = DurableActionRepositoryImpl(db_session)

    by_id = await repository.get_action(action_id)
    by_correlation = await repository.get_action(
        DurableActionCorrelation(user_id=user_id, request_correlation_id=request_correlation_id)
    )

    assert admission.claim_won
    assert by_id == by_correlation == admission.action
    assert by_id is not None
    _assert_owned_binding_fields(
        by_id,
        action_id=action_id,
        request_correlation_id=request_correlation_id,
        session_id=session_id,
        user_id=user_id,
        target=target,
        fallback_message_id=fallback_message_id,
    )
    assert by_id.state == DurableActionState.CLAIMED
    assert by_id.claim_owner_id is not None
    assert by_id.fence == 1
    assert by_id.lease_deadline is not None
    assert by_id.stop_requested_at is None
    assert by_id.terminal_result is None
    assert by_id.write_epoch_id is not None


@pytest.mark.asyncio
async def test_lifecycle_uses_strict_deadlines_and_atomic_settlement(db_session: AsyncSession) -> None:
    now = datetime.now(UTC)
    user_id = await create_test_user(db_session)
    session_id = uuid.uuid4()
    assistant_message_id = uuid.uuid4()
    await ChatSessionRepositoryImpl(db_session).create_session(
        build_test_session(
            session_id,
            user_id,
            title="durable action",
            created_at=now,
            last_activity=now,
        )
    )
    db_session.add(
        ChatMessage(
            id=assistant_message_id,
            session_id=session_id,
            user_id=user_id,
            role=MessageRole.ASSISTANT,
            parts=[],
            text_content="",
            created_at=now,
        )
    )
    epoch_id = make_write_epoch_id(
        (await db_session.execute(text("SELECT current_runtime_write_epoch_id()"))).scalar_one()
    )
    await db_session.flush()

    target = SendActionTarget(
        action_kind=DurableActionKind.SEND,
        user_message_id=uuid.uuid4(),
        parent_message_id=None,
        assistant_message_id=assistant_message_id,
    )
    encoded_target = json.dumps(
        target.model_dump(mode="json"),
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    action_id = uuid.uuid4()
    action = NewDurableAction(
        action_id=action_id,
        request_correlation_id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        kind=DurableActionKind.SEND,
        effect=SettlementEffect.HISTORY_BLOCKING,
        target=target,
        target_digest=hashlib.sha256(encoded_target).hexdigest(),
        assistant_message_id=assistant_message_id,
        base_revision=1,
        opened_revision=2,
        fallback_selection_kind=RuntimeSelectionKind.EMPTY,
        fallback_message_id=None,
    )
    repository = DurableActionRepositoryImpl(db_session)
    await _set_session_revision(db_session, session_id=session_id, revision=make_session_revision(2))

    db_before_open = (await db_session.execute(text("SELECT clock_timestamp()"))).scalar_one()
    persisted_action = await repository.open_action(action)
    db_after_open = (await db_session.execute(text("SELECT clock_timestamp()"))).scalar_one()
    assert persisted_action is not None
    assert db_before_open + DURABLE_ACTION_CLAIM_WINDOW <= persisted_action.claim_deadline
    assert persisted_action.claim_deadline <= db_after_open + DURABLE_ACTION_CLAIM_WINDOW
    assert persisted_action.write_epoch_id == epoch_id
    assert (
        await repository.get_action(
            DurableActionCorrelation(
                user_id=user_id,
                request_correlation_id=action.request_correlation_id,
            )
        )
        == persisted_action
    )
    unsettled = await repository.get_settlement(session_id)
    assert unsettled is not None
    assert unsettled.status == RuntimeHistoryStatus.UNSETTLED
    await db_session.execute(
        text("UPDATE durable_chat_actions SET claim_deadline = CURRENT_TIMESTAMP WHERE id = :action_id"),
        {"action_id": action_id},
    )
    assert (
        await repository.claim_action(
            action_id=action_id,
            owner_id=uuid.uuid4(),
        )
        is None
    )
    await db_session.execute(
        text(
            "UPDATE durable_chat_actions "
            "SET claim_deadline = CURRENT_TIMESTAMP + INTERVAL '30 seconds' "
            "WHERE id = :action_id"
        ),
        {"action_id": action_id},
    )

    owner_id = uuid.uuid4()
    claimed = await repository.claim_action(
        action_id=action_id,
        owner_id=owner_id,
    )
    assert claimed is not None
    assert claimed.fence == 1
    stopped = await repository.request_stop(
        action_id=action_id,
        session_id=session_id,
        user_id=user_id,
        assistant_message_id=assistant_message_id,
    )
    assert stopped is not None
    stopped_again = await repository.request_stop(
        action_id=action_id,
        session_id=session_id,
        user_id=user_id,
        assistant_message_id=assistant_message_id,
    )
    assert stopped_again is not None
    assert stopped_again.stop_requested_at == stopped.stop_requested_at

    terminal = TerminalSettlement(
        action_id=action_id,
        revision=make_session_revision(2),
        generation=make_settlement_generation(2),
        selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
        selected_message_id=assistant_message_id,
        result={"status": "stopped"},
    )
    assert not await repository.terminalize_action(
        action_id=action_id,
        owner_id=owner_id,
        fence=make_action_fence(2),
        opened_revision=make_session_revision(2),
        settlement=terminal,
    )
    assert await repository.terminalize_action(
        action_id=action_id,
        owner_id=owner_id,
        fence=make_action_fence(1),
        opened_revision=make_session_revision(2),
        settlement=terminal,
    )
    settled = await repository.get_settlement(session_id)
    assert settled is not None
    assert settled.status == RuntimeHistoryStatus.SETTLED
    assert settled.settled_revision == 2
    assert settled.selected_message_id == assistant_message_id
