"""Tests for transactional durable action admission."""

import uuid
from datetime import UTC, datetime

import pytest
from pydantic import BaseModel, ConfigDict

from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.durable_action_contract import (
    DurableActionTarget,
    RegenerateActionTarget,
    SendActionTarget,
)
from filomesa.domain.value_objects.durable_action_state import DurableActionRecord
from filomesa.domain.value_objects.durable_runtime_contract import (
    DurableActionKind,
    DurableActionState,
    RuntimeSelectionKind,
)
from filomesa.domain.value_objects.identifiers import (
    ActionId,
    MessageId,
    RequestCorrelationId,
    SessionId,
    SessionRevision,
    UserId,
)
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.usecase.chat.durable_action_admission import _claim, _validate_fallback, admit_durable_action
from tests.durable_action_proof_matrix import (
    ADMISSION_NON_EFFECT_SURFACES,
)
from tests.factories import (
    make_session_revision,
)
from tests.unit.stubs.message_factory import make_text_message
from tests.unit.stubs.unit_of_work import StubUnitOfWork


class _SendAdmissionFixture(BaseModel):
    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    uow: StubUnitOfWork
    session_id: SessionId
    user_id: UserId
    user_message_id: MessageId
    assistant_message_id: MessageId
    correlation_id: RequestCorrelationId
    target: SendActionTarget


class _RetryMutation(BaseModel):
    model_config = ConfigDict(frozen=True)

    request_correlation_id: RequestCorrelationId | None = None
    session_id: SessionId | None = None
    user_id: UserId | None = None
    target: DurableActionTarget | None = None
    base_revision: SessionRevision | None = None
    opened_revision: SessionRevision | None = None
    fallback_selection_kind: RuntimeSelectionKind | None = None
    fallback_message_id: MessageId | None = None


async def _send_fixture() -> _SendAdmissionFixture:
    uow = StubUnitOfWork()
    session_id: SessionId = uuid.uuid4()
    user_id: UserId = uuid.uuid4()
    user_message_id: MessageId = uuid.uuid4()
    assistant_message_id: MessageId = uuid.uuid4()
    correlation_id: RequestCorrelationId = uuid.uuid4()
    await uow.chat_session_command.create_session(
        ChatSession(id=session_id, user_id=user_id, title="Durable", revision=2)
    )
    await uow.chat_message_command.add_session_message(
        session_id,
        make_text_message(
            MessageRole.USER,
            "hello",
            message_id=user_message_id,
            session_id=session_id,
            user_id=user_id,
        ),
    )
    return _SendAdmissionFixture(
        uow=uow,
        session_id=session_id,
        user_id=user_id,
        user_message_id=user_message_id,
        assistant_message_id=assistant_message_id,
        correlation_id=correlation_id,
        target=SendActionTarget(
            action_kind=DurableActionKind.SEND,
            user_message_id=user_message_id,
            parent_message_id=None,
            assistant_message_id=assistant_message_id,
        ),
    )


async def _admit_send_fixture(
    fixture: _SendAdmissionFixture,
    *,
    action_id: ActionId | None = None,
    request_correlation_id: RequestCorrelationId | None = None,
    session_id: SessionId | None = None,
    user_id: UserId | None = None,
    target: DurableActionTarget | None = None,
    base_revision: SessionRevision | None = None,
    opened_revision: SessionRevision | None = None,
    fallback_selection_kind: RuntimeSelectionKind | None = None,
    fallback_message_id: MessageId | None = None,
) -> DurableActionRecord:
    admission = await admit_durable_action(
        uow=fixture.uow,
        action_id=action_id or uuid.uuid4(),
        request_correlation_id=request_correlation_id or fixture.correlation_id,
        session_id=session_id or fixture.session_id,
        user_id=user_id or fixture.user_id,
        target=target or fixture.target,
        base_revision=base_revision or make_session_revision(1),
        opened_revision=opened_revision or make_session_revision(2),
        fallback_selection_kind=fallback_selection_kind or RuntimeSelectionKind.SELECTED_LEAF,
        fallback_message_id=fallback_message_id if fallback_message_id is not None else fixture.user_message_id,
    )
    return admission.action


async def _admission_snapshot(uow: StubUnitOfWork, session_id: SessionId) -> dict[str, object]:
    messages = await uow.chat_message_list.list_session_messages(session_id, 0, None, "asc")
    session = await uow.chat_session_query.get_session_by_id(session_id)
    durable = uow.durable_action
    return {
        "durable action row": tuple(sorted(durable.actions.items())),
        "settlement header": tuple(sorted(durable.settlements.items())),
        "message graph": tuple((message.id, message.role, message.parent_chat_message_id) for message in messages),
        "session revision": None if session is None else session.revision,
    }


def _mutated_retry(  # pyright: ignore[reportUnusedFunction]  # Used by test_durable_action_admission_fallback.py
    field: str, fixture: _SendAdmissionFixture
) -> _RetryMutation:
    other_message_id: MessageId = uuid.uuid4()
    changed_target = fixture.target.model_copy(update={"assistant_message_id": other_message_id})
    changed_kind_target = RegenerateActionTarget(
        action_kind=DurableActionKind.REGENERATE,
        source_assistant_message_id=fixture.user_message_id,
        parent_user_message_id=fixture.user_message_id,
        assistant_message_id=other_message_id,
    )
    if field == "request_correlation_id":
        return _RetryMutation(request_correlation_id=uuid.uuid4())
    if field == "session_id":
        return _RetryMutation(session_id=uuid.uuid4())
    if field == "user_id":
        return _RetryMutation(user_id=uuid.uuid4())
    if field in {"kind", "effect"}:
        return _RetryMutation(target=changed_kind_target)
    if field in {"target", "target_digest", "assistant_message_id"}:
        return _RetryMutation(target=changed_target)
    if field == "base_revision":
        return _RetryMutation(base_revision=make_session_revision(3))
    if field == "opened_revision":
        return _RetryMutation(opened_revision=make_session_revision(3))
    if field == "fallback_selection_kind":
        return _RetryMutation(fallback_selection_kind=RuntimeSelectionKind.EMPTY)
    if field == "fallback_message_id":
        return _RetryMutation(fallback_message_id=other_message_id)
    raise AssertionError(f"Unknown retry mutation field: {field}")


@pytest.mark.asyncio
async def test_validates_binding_then_opens_and_claims_exact_action() -> None:
    uow = StubUnitOfWork()
    session_id = uuid.uuid4()
    user_id = uuid.uuid4()
    user_message_id = uuid.uuid4()
    assistant_message_id = uuid.uuid4()
    await uow.chat_session_command.create_session(
        ChatSession(id=session_id, user_id=user_id, title="Durable", revision=2)
    )
    await uow.chat_message_command.add_session_message(
        session_id,
        make_text_message(
            MessageRole.USER,
            "hello",
            message_id=user_message_id,
            session_id=session_id,
            user_id=user_id,
        ),
    )
    durable = uow.durable_action
    durable.db_now = datetime(2026, 7, 23, tzinfo=UTC)
    action_id = uuid.uuid4()

    result = await admit_durable_action(
        uow=uow,
        action_id=action_id,
        request_correlation_id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        target=SendActionTarget(
            action_kind=DurableActionKind.SEND,
            user_message_id=user_message_id,
            parent_message_id=None,
            assistant_message_id=assistant_message_id,
        ),
        base_revision=make_session_revision(1),
        opened_revision=make_session_revision(2),
        fallback_selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
        fallback_message_id=user_message_id,
    )

    assert result.claim_won
    assert result.action.action_id == action_id
    assert result.action.state == DurableActionState.CLAIMED
    assert result.action.fence == 1
    assert result.action.write_epoch_id is None


@pytest.mark.asyncio
async def test_fallback_validation_rejects_empty_selection_with_non_empty_graph_and_selected_without_message() -> None:
    fixture = await _send_fixture()

    with pytest.raises(AppException, match="empty fallback"):
        await _validate_fallback(
            fixture.uow,
            fixture.session_id,
            RuntimeSelectionKind.EMPTY,
            None,
        )

    with pytest.raises(AppException, match="selected fallback requires a message"):
        await _validate_fallback(
            fixture.uow,
            fixture.session_id,
            RuntimeSelectionKind.SELECTED_LEAF,
            None,
        )


@pytest.mark.asyncio
async def test_fallback_validation_accepts_empty_selection_for_empty_graph() -> None:
    result = await _validate_fallback(
        StubUnitOfWork(),
        uuid.uuid4(),
        RuntimeSelectionKind.EMPTY,
        None,
    )

    assert result is None


@pytest.mark.asyncio
async def test_admission_rejects_binding_proof_mismatch(monkeypatch: pytest.MonkeyPatch) -> None:
    import filomesa.usecase.chat.durable_action_admission as admission_module

    fixture = await _send_fixture()

    async def mismatched_binding(*args: object, **kwargs: object) -> object:
        del args, kwargs
        return type("Binding", (), {"action_kind": DurableActionKind.REGENERATE, "target_digest": "wrong"})()

    monkeypatch.setattr(admission_module, "validate_durable_action_binding", mismatched_binding)

    with pytest.raises(AppException, match="binding proof mismatch"):
        await _admit_send_fixture(fixture)


@pytest.mark.asyncio
async def test_claim_reports_conflict_when_action_disappears_during_claim(monkeypatch: pytest.MonkeyPatch) -> None:
    fixture = await _send_fixture()
    opened = await _admit_send_fixture(fixture)
    durable = fixture.uow.durable_action
    durable.actions[opened.action_id] = opened.model_copy(update={"state": DurableActionState.OPEN})

    async def missing_claim(*args: object, **kwargs: object) -> None:
        del args, kwargs
        durable.actions.pop(opened.action_id)
        return None

    monkeypatch.setattr(durable, "claim_action", missing_claim)

    with pytest.raises(AppException, match="Durable action disappeared"):
        await _claim(fixture.uow, opened)


@pytest.mark.asyncio
async def test_fallback_validation_rejects_missing_and_non_leaf_message() -> None:
    fixture = await _send_fixture()
    child = make_text_message(
        MessageRole.ASSISTANT,
        "child",
        message_id=uuid.uuid4(),
        session_id=fixture.session_id,
        user_id=fixture.user_id,
    )
    child.parent_chat_message_id = fixture.user_message_id
    await fixture.uow.chat_message_command.add_session_message(fixture.session_id, child)

    with pytest.raises(AppException, match="fallback message does not exist"):
        await _validate_fallback(
            fixture.uow,
            fixture.session_id,
            RuntimeSelectionKind.SELECTED_LEAF,
            uuid.uuid4(),
        )

    with pytest.raises(AppException, match="fallback message is not a leaf"):
        await _validate_fallback(
            fixture.uow,
            fixture.session_id,
            RuntimeSelectionKind.SELECTED_LEAF,
            fixture.user_message_id,
        )


@pytest.mark.asyncio
async def test_rejects_target_message_from_another_session_before_open() -> None:
    uow = StubUnitOfWork()
    session_id = uuid.uuid4()
    other_session_id = uuid.uuid4()
    user_id = uuid.uuid4()
    message_id = uuid.uuid4()
    await uow.chat_session_command.create_session(ChatSession(id=session_id, user_id=user_id, title="one"))
    await uow.chat_session_command.create_session(ChatSession(id=other_session_id, user_id=user_id, title="two"))
    await uow.chat_message_command.add_session_message(
        other_session_id,
        make_text_message(
            MessageRole.USER,
            "wrong session",
            message_id=message_id,
            session_id=other_session_id,
            user_id=user_id,
        ),
    )

    before = await _admission_snapshot(uow, session_id)

    with pytest.raises(AppException, match="not in the session"):
        await admit_durable_action(
            uow=uow,
            action_id=uuid.uuid4(),
            request_correlation_id=uuid.uuid4(),
            session_id=session_id,
            user_id=user_id,
            target=SendActionTarget(
                action_kind=DurableActionKind.SEND,
                user_message_id=message_id,
                parent_message_id=None,
                assistant_message_id=uuid.uuid4(),
            ),
            base_revision=make_session_revision(1),
            opened_revision=make_session_revision(2),
            fallback_selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
            fallback_message_id=message_id,
        )
    assert await _admission_snapshot(uow, session_id) == before
    assert set(before) == set(ADMISSION_NON_EFFECT_SURFACES)


@pytest.mark.asyncio
async def test_correlation_retry_uses_exact_binding_not_the_new_action_id() -> None:
    uow = StubUnitOfWork()
    session_id = uuid.uuid4()
    user_id = uuid.uuid4()
    user_message_id = uuid.uuid4()
    assistant_message_id = uuid.uuid4()
    correlation_id = uuid.uuid4()
    await uow.chat_session_command.create_session(
        ChatSession(id=session_id, user_id=user_id, title="Durable", revision=2)
    )
    await uow.chat_message_command.add_session_message(
        session_id,
        make_text_message(
            MessageRole.USER,
            "hello",
            message_id=user_message_id,
            session_id=session_id,
            user_id=user_id,
        ),
    )
    target = SendActionTarget(
        action_kind=DurableActionKind.SEND,
        user_message_id=user_message_id,
        parent_message_id=None,
        assistant_message_id=assistant_message_id,
    )
    first = await admit_durable_action(
        uow=uow,
        action_id=uuid.uuid4(),
        request_correlation_id=correlation_id,
        session_id=session_id,
        user_id=user_id,
        target=target,
        base_revision=make_session_revision(1),
        opened_revision=make_session_revision(2),
        fallback_selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
        fallback_message_id=user_message_id,
    )
    retried = await admit_durable_action(
        uow=uow,
        action_id=uuid.uuid4(),
        request_correlation_id=correlation_id,
        session_id=session_id,
        user_id=user_id,
        target=target,
        base_revision=make_session_revision(1),
        opened_revision=make_session_revision(2),
        fallback_selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
        fallback_message_id=user_message_id,
    )

    assert first.claim_won
    assert not retried.claim_won
    assert retried.action.action_id == first.action.action_id
    assert len(uow.durable_action.actions) == 1


@pytest.mark.asyncio
async def test_correlation_retry_rejects_a_changed_opened_revision() -> None:
    uow = StubUnitOfWork()
    session_id = uuid.uuid4()
    user_id = uuid.uuid4()
    user_message_id = uuid.uuid4()
    assistant_message_id = uuid.uuid4()
    correlation_id = uuid.uuid4()
    await uow.chat_session_command.create_session(
        ChatSession(id=session_id, user_id=user_id, title="Durable", revision=2)
    )
    await uow.chat_message_command.add_session_message(
        session_id,
        make_text_message(
            MessageRole.USER, "hello", message_id=user_message_id, session_id=session_id, user_id=user_id
        ),
    )
    target = SendActionTarget(
        action_kind=DurableActionKind.SEND,
        user_message_id=user_message_id,
        parent_message_id=None,
        assistant_message_id=assistant_message_id,
    )
    await admit_durable_action(
        uow=uow,
        action_id=uuid.uuid4(),
        request_correlation_id=correlation_id,
        session_id=session_id,
        user_id=user_id,
        target=target,
        base_revision=make_session_revision(1),
        opened_revision=make_session_revision(2),
        fallback_selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
        fallback_message_id=user_message_id,
    )

    with pytest.raises(AppException, match="binding conflicts"):
        await admit_durable_action(
            uow=uow,
            action_id=uuid.uuid4(),
            request_correlation_id=correlation_id,
            session_id=session_id,
            user_id=user_id,
            target=target,
            base_revision=make_session_revision(1),
            opened_revision=make_session_revision(3),
            fallback_selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
            fallback_message_id=user_message_id,
        )

    assert len(uow.durable_action.actions) == 1
