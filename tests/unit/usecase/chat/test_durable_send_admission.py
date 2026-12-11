"""Focused tests for durable send admission replay semantics."""

from __future__ import annotations

import uuid

import pytest

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.durable_action_contract import SendActionTarget
from filomesa.domain.value_objects.durable_runtime_contract import DurableActionKind
from filomesa.domain.value_objects.identifiers import SessionRevision
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.usecase.chat import durable_send_admission
from filomesa.usecase.chat.durable_send_admission import persist_initial_message_and_admit
from filomesa.usecase.common.persisted_mutation_execution import (
    PersistedMessageMutationResult,
    PersistedMutationExecutionEvidence,
)
from filomesa.usecase.common.persisted_mutation_policy import (
    PersistedMutationCallerKind,
    PersistedMutationConflictPolicy,
    PersistedMutationId,
    PersistedMutationRevisionBatonSource,
    PersistedMutationStepKind,
)
from tests.factories import (
    make_session_revision,
)
from tests.unit.stubs.message_factory import make_text_message
from tests.unit.stubs.unit_of_work import StubUnitOfWork


async def _seed_send_replay() -> tuple[StubUnitOfWork, ChatMessage, uuid.UUID, uuid.UUID, uuid.UUID, uuid.UUID]:
    uow = StubUnitOfWork()
    session_id = uuid.uuid4()
    user_id = uuid.uuid4()
    user_message_id = uuid.uuid4()
    assistant_message_id = uuid.uuid4()
    user_message = make_text_message(
        MessageRole.USER,
        "hello",
        message_id=user_message_id,
        session_id=session_id,
        user_id=user_id,
    )
    await uow.chat_session_command.create_session(
        ChatSession(id=session_id, user_id=user_id, title="durable", revision=make_session_revision(2))
    )
    await uow.chat_message_command.add_session_message(session_id, user_message)
    return uow, user_message, session_id, user_id, user_message_id, assistant_message_id


def _replayed_evidence(session_id: uuid.UUID, message_id: uuid.UUID) -> PersistedMutationExecutionEvidence:
    return PersistedMutationExecutionEvidence(
        mutation_id=PersistedMutationId.SEND_USER_MESSAGE,
        persisted_step_kind=PersistedMutationStepKind.USER_MESSAGE_PERSIST,
        conflict_policy=PersistedMutationConflictPolicy.RETRY_NOOP,
        source=PersistedMutationRevisionBatonSource.EXISTING_SESSION_RETRY,
        caller_kind=PersistedMutationCallerKind.CHAT_STREAM_SEND_API,
        session_id=session_id,
        session_revision=make_session_revision(2),
        message_id=message_id,
        replayed=True,
    )


@pytest.mark.asyncio
async def test_replayed_history_blocking_send_bumps_revision_before_admission(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    uow, user_message, session_id, user_id, user_message_id, assistant_message_id = await _seed_send_replay()

    async def replay_mutation(*args: object, **kwargs: object) -> PersistedMessageMutationResult:
        del args, kwargs
        return PersistedMessageMutationResult(
            message=user_message,
            session_revision=make_session_revision(2),
            evidence=_replayed_evidence(session_id, user_message_id),
        )

    monkeypatch.setattr(durable_send_admission, "execute_retry_noop_message_mutation", replay_mutation)

    result = await persist_initial_message_and_admit(
        uow=uow,
        user_message=user_message,
        session_id=session_id,
        user_id=user_id,
        message_id=user_message_id,
        expected_revision=make_session_revision(1),
        action_id=uuid.uuid4(),
        request_correlation_id=uuid.uuid4(),
        target=SendActionTarget(
            action_kind=DurableActionKind.SEND,
            user_message_id=user_message_id,
            parent_message_id=None,
            assistant_message_id=assistant_message_id,
        ),
    )

    assert result.evidence.replayed is True
    assert result.action.base_revision == 2
    assert result.action.opened_revision == 3


@pytest.mark.asyncio
async def test_replayed_history_blocking_send_classifies_failed_revision_bump(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    uow, user_message, session_id, user_id, user_message_id, assistant_message_id = await _seed_send_replay()
    classified: list[SessionRevision] = []

    async def replay_mutation(*args: object, **kwargs: object) -> PersistedMessageMutationResult:
        del args, kwargs
        return PersistedMessageMutationResult(
            message=user_message,
            session_revision=make_session_revision(2),
            evidence=_replayed_evidence(session_id, user_message_id),
        )

    async def reject_bump(*args: object, **kwargs: object) -> None:
        del args, kwargs
        return None

    async def classify(*args: object, expected_revision: SessionRevision, **kwargs: object) -> None:
        del args, kwargs
        classified.append(expected_revision)
        raise AppException(ChatErrorCode.SESSION_REVISION_CONFLICT, "classified revision miss")

    monkeypatch.setattr(durable_send_admission, "execute_retry_noop_message_mutation", replay_mutation)
    monkeypatch.setattr(uow.chat_session_command, "bump_session_revision_for_user", reject_bump)
    monkeypatch.setattr(durable_send_admission, "classify_session_revision_miss", classify)

    with pytest.raises(AppException, match="classified revision miss"):
        await persist_initial_message_and_admit(
            uow=uow,
            user_message=user_message,
            session_id=session_id,
            user_id=user_id,
            message_id=user_message_id,
            expected_revision=make_session_revision(1),
            action_id=uuid.uuid4(),
            request_correlation_id=uuid.uuid4(),
            target=SendActionTarget(
                action_kind=DurableActionKind.SEND,
                user_message_id=user_message_id,
                parent_message_id=None,
                assistant_message_id=assistant_message_id,
            ),
        )

    assert classified == [make_session_revision(2)]
