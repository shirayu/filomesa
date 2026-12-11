"""Regression coverage for DB-bound durable action target binding."""

import uuid
from datetime import UTC, datetime

import pytest

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.content_part import ContentPartType, TextPart
from filomesa.domain.value_objects.durable_action_contract import (
    ContinueActionTarget,
    DurableActionTarget,
    EditSubmitActionTarget,
    RegenerateActionTarget,
    ResendActionTarget,
    SendActionTarget,
)
from filomesa.domain.value_objects.durable_action_state import SessionSettlementRecord
from filomesa.domain.value_objects.durable_runtime_contract import (
    DurableActionKind,
    RuntimeHistoryStatus,
    RuntimeSelectionKind,
)
from filomesa.domain.value_objects.identifiers import (
    MessageId,
    SessionId,
    UserId,
)
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.usecase.chat.durable_action_admission import admit_durable_action
from filomesa.usecase.chat.durable_action_binding import validate_durable_action_binding
from filomesa.usecase.chat.durable_tree_action_admission import admit_tree_stable_action
from tests.durable_action_proof_matrix import ALL_DURABLE_ACTION_KINDS
from tests.factories import (
    make_session_revision,
    make_settlement_generation,
)
from tests.unit.stubs.unit_of_work import StubUnitOfWork


async def _message(
    uow: StubUnitOfWork,
    session_id: SessionId,
    user_id: UserId,
    role: MessageRole,
    parent_id: MessageId | None,
) -> MessageId:
    message_id: MessageId = uuid.uuid4()
    await uow.chat_message_command.add_session_message(
        session_id,
        ChatMessage(
            id=message_id,
            session_id=session_id,
            user_id=user_id,
            role=role,
            parts=[TextPart(type=ContentPartType.TEXT, text=role.value)],
            parent_chat_message_id=parent_id,
            created_at=datetime.now(UTC),
        ),
    )
    return message_id


async def _target(kind: DurableActionKind) -> tuple[StubUnitOfWork, SessionId, UserId, DurableActionTarget, MessageId]:
    uow = StubUnitOfWork()
    session_id: SessionId = uuid.uuid4()
    user_id: UserId = uuid.uuid4()
    await uow.chat_session_command.create_session(
        ChatSession(id=session_id, user_id=user_id, title="binding", revision=2)
    )
    root = await _message(uow, session_id, user_id, MessageRole.USER, None)
    parent = await _message(uow, session_id, user_id, MessageRole.ASSISTANT, root)
    source_user = await _message(uow, session_id, user_id, MessageRole.USER, parent)
    source_assistant = await _message(uow, session_id, user_id, MessageRole.ASSISTANT, source_user)
    new_user = await _message(uow, session_id, user_id, MessageRole.USER, parent)
    new_assistant: MessageId = uuid.uuid4()
    if kind is DurableActionKind.SEND:
        target: DurableActionTarget = SendActionTarget(
            action_kind=kind, user_message_id=new_user, parent_message_id=parent, assistant_message_id=new_assistant
        )
    elif kind is DurableActionKind.EDIT_SUBMIT:
        target = EditSubmitActionTarget(
            action_kind=kind,
            source_user_message_id=source_user,
            edited_user_message_id=new_user,
            parent_message_id=parent,
            assistant_message_id=new_assistant,
        )
    elif kind is DurableActionKind.RESEND:
        target = ResendActionTarget(
            action_kind=kind,
            source_user_message_id=source_user,
            resent_user_message_id=new_user,
            parent_message_id=parent,
            assistant_message_id=new_assistant,
        )
    elif kind is DurableActionKind.REGENERATE:
        target = RegenerateActionTarget(
            action_kind=kind,
            source_assistant_message_id=source_assistant,
            parent_user_message_id=source_user,
            assistant_message_id=new_assistant,
        )
    else:
        target = ContinueActionTarget(
            action_kind=kind,
            source_assistant_message_id=source_assistant,
            parent_message_id=source_user,
            assistant_message_id=new_assistant,
            delete_source=False,
        )
    return uow, session_id, user_id, target, new_user


async def _admit(
    uow: StubUnitOfWork, session_id: SessionId, user_id: UserId, target: DurableActionTarget, fallback: MessageId
) -> None:
    await admit_durable_action(
        uow=uow,
        action_id=uuid.uuid4(),
        request_correlation_id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        target=target,
        base_revision=make_session_revision(1),
        opened_revision=make_session_revision(
            2 if target.action_kind.value in {"send", "edit-submit", "resend"} else 1
        ),
        fallback_selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
        fallback_message_id=fallback,
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ALL_DURABLE_ACTION_KINDS)
async def test_each_action_kind_requires_a_db_bound_legal_target(kind: DurableActionKind) -> None:
    uow, session_id, user_id, target, fallback = await _target(kind)

    await _admit(uow, session_id, user_id, target, fallback)

    assert len(uow.durable_action.actions) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ALL_DURABLE_ACTION_KINDS)
async def test_each_action_kind_rejects_a_new_id_alias(kind: DurableActionKind) -> None:
    uow, session_id, user_id, target, fallback = await _target(kind)
    target_identity = next(
        value
        for name, value in target
        if name not in {"action_kind", "delete_source", "edited_content_digest"} and value is not None
    )

    with pytest.raises(AppException, match="identities must be distinct"):
        await _admit(
            uow,
            session_id,
            user_id,
            target.model_copy(update={"assistant_message_id": target_identity}),
            fallback,
        )

    assert not uow.durable_action.actions


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", [DurableActionKind.EDIT_SUBMIT, DurableActionKind.RESEND])
async def test_history_rewrite_rejects_the_new_user_message_with_a_wrong_parent(kind: DurableActionKind) -> None:
    uow, session_id, user_id, target, fallback = await _target(kind)
    wrong_parent = await _message(uow, session_id, user_id, MessageRole.ASSISTANT, None)
    replacement = await _message(uow, session_id, user_id, MessageRole.USER, wrong_parent)
    field = "edited_user_message_id" if kind is DurableActionKind.EDIT_SUBMIT else "resent_user_message_id"

    with pytest.raises(AppException, match="new user parent binding does not match"):
        await _admit(uow, session_id, user_id, target.model_copy(update={field: replacement}), fallback)

    assert not uow.durable_action.actions


@pytest.mark.asyncio
async def test_binding_rejects_assistant_message_identity_already_persisted_in_session() -> None:
    uow, session_id, _user_id, target, _fallback = await _target(DurableActionKind.SEND)
    assert isinstance(target, SendActionTarget)
    await uow.chat_message_command.add_session_message(
        session_id,
        ChatMessage(
            id=target.assistant_message_id,
            session_id=session_id,
            user_id=_user_id,
            role=MessageRole.ASSISTANT,
            parts=[TextPart(type=ContentPartType.TEXT, text="already persisted")],
            parent_chat_message_id=target.user_message_id,
            created_at=datetime.now(UTC),
        ),
    )

    with pytest.raises(AppException, match="assistant message identity is already persisted"):
        await validate_durable_action_binding(
            uow=uow,
            session_id=session_id,
            target=target,
        )


@pytest.mark.asyncio
async def test_binding_rejects_assistant_message_identity_already_persisted_in_another_session() -> None:
    uow, session_id, user_id, target, _fallback = await _target(DurableActionKind.SEND)
    other_session_id = uuid.uuid4()
    await uow.chat_session_command.create_session(
        ChatSession(id=other_session_id, user_id=user_id, title="other", revision=1)
    )
    await uow.chat_message_command.add_session_message(
        other_session_id,
        ChatMessage(
            id=target.assistant_message_id,
            session_id=other_session_id,
            user_id=user_id,
            role=MessageRole.ASSISTANT,
            parts=[TextPart(type=ContentPartType.TEXT, text="already persisted elsewhere")],
            created_at=datetime.now(UTC),
        ),
    )

    with pytest.raises(AppException, match="assistant message identity is already persisted"):
        await validate_durable_action_binding(
            uow=uow,
            session_id=session_id,
            target=target,
        )


@pytest.mark.asyncio
async def test_send_binding_rejects_parent_mismatch() -> None:
    uow, session_id, _user_id, target, _fallback = await _target(DurableActionKind.SEND)
    wrong_parent = uuid.uuid4()

    with pytest.raises(AppException, match="send parent binding does not match"):
        await validate_durable_action_binding(
            uow=uow,
            session_id=session_id,
            target=target.model_copy(update={"parent_message_id": wrong_parent}),
        )


@pytest.mark.asyncio
@pytest.mark.parametrize("parent_role", [MessageRole.USER, MessageRole.SYSTEM])
async def test_send_binding_accepts_any_persisted_parent_role(parent_role: MessageRole) -> None:
    uow, session_id, _user_id, target, _fallback = await _target(DurableActionKind.SEND)
    parent = await _message(uow, session_id, _user_id, parent_role, None)
    user_message = await _message(uow, session_id, _user_id, MessageRole.USER, parent)
    valid_target = target.model_copy(update={"user_message_id": user_message, "parent_message_id": parent})

    binding = await validate_durable_action_binding(uow=uow, session_id=session_id, target=valid_target)

    assert binding.action_kind is DurableActionKind.SEND


@pytest.mark.asyncio
async def test_history_rewrite_rejects_source_parent_mismatch() -> None:
    uow, session_id, _user_id, target, _fallback = await _target(DurableActionKind.EDIT_SUBMIT)

    with pytest.raises(AppException, match="edit source parent binding does not match"):
        await validate_durable_action_binding(
            uow=uow,
            session_id=session_id,
            target=target.model_copy(update={"parent_message_id": uuid.uuid4()}),
        )


@pytest.mark.asyncio
async def test_regenerate_and_continue_reject_parent_binding_mismatch() -> None:
    for kind, message in (
        (DurableActionKind.REGENERATE, "regenerate parent binding does not match"),
        (DurableActionKind.CONTINUE, "continue parent binding does not match"),
    ):
        uow, session_id, _user_id, target, fallback = await _target(kind)
        with pytest.raises(AppException, match=message):
            await validate_durable_action_binding(
                uow=uow,
                session_id=session_id,
                target=target.model_copy(
                    update={
                        "parent_user_message_id": fallback,
                    }
                    if kind is DurableActionKind.REGENERATE
                    else {"parent_message_id": fallback}
                ),
            )


@pytest.mark.asyncio
async def test_binding_rejects_missing_message_and_wrong_role() -> None:
    uow, session_id, _user_id, target, _fallback = await _target(DurableActionKind.SEND)
    missing_target = target.model_copy(update={"user_message_id": uuid.uuid4()})
    with pytest.raises(AppException, match="not in the session"):
        await validate_durable_action_binding(uow=uow, session_id=session_id, target=missing_target)

    assistant = await _message(uow, session_id, _user_id, MessageRole.ASSISTANT, None)
    with pytest.raises(AppException, match="role does not match"):
        await validate_durable_action_binding(
            uow=uow,
            session_id=session_id,
            target=target.model_copy(update={"user_message_id": assistant, "parent_message_id": None}),
        )


@pytest.mark.asyncio
async def test_tree_stable_wrapper_retry_uses_correlation_not_the_new_action_id() -> None:
    uow, session_id, user_id, target, fallback = await _target(DurableActionKind.CONTINUE)
    durable = uow.durable_action
    correlation_id = uuid.uuid4()
    durable.settlements[session_id] = SessionSettlementRecord(
        session_id=session_id,
        status=RuntimeHistoryStatus.SETTLED,
        settled_revision=make_session_revision(2),
        settlement_generation=make_settlement_generation(1),
        selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
        selected_message_id=fallback,
        settled_action_id=None,
        updated_at=durable.db_now,
    )
    first = await admit_tree_stable_action(
        uow=uow,
        action_id=uuid.uuid4(),
        request_correlation_id=correlation_id,
        session_id=session_id,
        user_id=user_id,
        expected_revision=make_session_revision(2),
        target=target,
    )
    durable.settlements[session_id] = durable.settlements[session_id].model_copy(
        update={
            "status": RuntimeHistoryStatus.UNSETTLED,
            "settled_revision": None,
            "selection_kind": None,
            "selected_message_id": None,
        }
    )

    with pytest.raises(AppException, match="already active or terminal"):
        await admit_tree_stable_action(
            uow=uow,
            action_id=uuid.uuid4(),
            request_correlation_id=correlation_id,
            session_id=session_id,
            user_id=user_id,
            expected_revision=make_session_revision(2),
            target=target,
        )

    assert tuple(durable.actions.values()) == (first,)
