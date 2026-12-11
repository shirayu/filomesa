"""Ordered effect proof: control frame precedes provider acquisition for every action kind.

Closes stream.order and stream.provider-after-control: each of the five public durable
action kinds (send, edit-submit, resend, regenerate, continue) must run admission before
runtime, and yield the public control frame before acquiring the provider resource. The
spy below observes the real production generator returned by
SendChatMessageUseCase/ContinueAssistantMessageUseCase.execute() -- it does not
reimplement the ordering logic under test.

Fixtures pre-seed an OPEN DurableActionRecord (mirroring how a real session already has
an open action ready to be claimed on retry) plus an UNSETTLED settlement header. This
avoids depending on the SETTLED-to-UNSETTLED header transition that only the real
database repository performs inside open_action(); the in-memory stub used across this
test suite does not model that transition, so tests exercising a *fresh* admission use
this pre-opened shape instead, matching the "existing OPEN action" branch of
admit_durable_action's own retry/idempotency handling.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.services.llm_provider import LLMProviderInterface
from filomesa.domain.services.media_storage import MediaStorageInterface
from filomesa.domain.services.provider_registry import ProviderRegistryInterface
from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.chat_stream_event import ChatStreamEvent
from filomesa.domain.value_objects.content_part import ContentPartType, TextPart
from filomesa.domain.value_objects.durable_action_contract import (
    ACTION_EFFECT_BY_KIND,
    ContinueActionTarget,
    DurableActionTarget,
    EditSubmitActionTarget,
    RegenerateActionTarget,
    ResendActionTarget,
    SendActionTarget,
)
from filomesa.domain.value_objects.durable_action_state import DurableActionRecord, SessionSettlementRecord
from filomesa.domain.value_objects.durable_action_target import durable_action_target_digest
from filomesa.domain.value_objects.durable_runtime_contract import (
    DurableActionKind,
    DurableActionState,
    RuntimeHistoryStatus,
    RuntimeSelectionKind,
)
from filomesa.domain.value_objects.identifiers import (
    ActionId,
    MessageId,
    RequestCorrelationId,
    SessionId,
    UserId,
)
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.model_metadata import ModelCapabilities
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.presentation.streaming import serialize_chat_stream_event
from filomesa.usecase.chat.continue_assistant_message import (
    ContinueAssistantMessageUseCase,
    ContinueAssistantMessageUseCaseRequest,
)
from filomesa.usecase.chat.send_chat_message import SendChatMessageUseCase, SendChatMessageUseCaseRequest
from tests.durable_action_proof_matrix import ALL_DURABLE_ACTION_KINDS
from tests.factories import (
    make_session_revision,
    make_settlement_generation,
    make_typed_double,
)
from tests.unit.stubs.chat_stream_events import event_from_sse_fixture
from tests.unit.stubs.unit_of_work import StubUnitOfWork


class _EffectSpyProvider:
    """Records "provider_acquisition" the moment the provider is asked to stream.

    Not a Mock: a plain recording stub so the moment of the call (relative to chunks
    already consumed from the generator) is unambiguous to the test, independent of
    any mock-library iteration/call-order quirks.
    """

    def __init__(self, effects: list[str], *, stream_chunks: tuple[str, ...] = ("data: [DONE]\n\n",)) -> None:
        self._effects = effects
        self._stream_chunks = stream_chunks

    def stream_chat_from_messages(self, *args: Any, **kwargs: Any):
        self._effects.append("provider_acquisition")

        async def _chunks():
            for chunk in self._stream_chunks:
                yield event_from_sse_fixture(chunk)

        return _chunks()


def _typed_effect_provider(
    effects: list[str], *, stream_chunks: tuple[str, ...] = ("data: [DONE]\n\n",)
) -> LLMProviderInterface:
    spy = _EffectSpyProvider(effects, stream_chunks=stream_chunks)
    return make_typed_double(LLMProviderInterface, stream_chat_from_messages=spy.stream_chat_from_messages)


class _StaticRegistry:
    def __init__(self, provider: LLMProviderInterface) -> None:
        self._provider = provider

    async def resolve_async(self, model_identifier: ModelIdentifier) -> LLMProviderInterface:
        del model_identifier
        return self._provider


class _NullStorage:
    async def get(self, storage_key: str) -> bytes:
        raise AssertionError(f"unexpected storage read: {storage_key}")


async def _message(
    uow: StubUnitOfWork,
    session_id: SessionId,
    user_id: UserId,
    role: MessageRole,
    parent_id: MessageId | None,
) -> tuple[ChatMessage, MessageId]:
    message_id: MessageId = uuid.uuid4()
    message = ChatMessage(
        id=message_id,
        session_id=session_id,
        user_id=user_id,
        role=role,
        parts=[TextPart(type=ContentPartType.TEXT, text=role.value)],
        parent_chat_message_id=parent_id,
        created_at=datetime.now(UTC),
    )
    await uow.chat_message_command.add_session_message(session_id, message)
    return message, message_id


class _KindFixture:
    def __init__(
        self,
        *,
        uow: StubUnitOfWork,
        session_id: SessionId,
        user_id: UserId,
        target: DurableActionTarget,
        request_message: ChatMessage,
        action_id: ActionId,
        request_correlation_id: RequestCorrelationId,
    ) -> None:
        self.uow = uow
        self.session_id = session_id
        self.user_id = user_id
        self.target = target
        self.request_message = request_message
        self.action_id = action_id
        self.request_correlation_id = request_correlation_id


async def _build_fixture(kind: DurableActionKind) -> _KindFixture:
    """Build a real, DB-bound session/message graph, target, and pre-opened action.

    Mirrors tests/unit/usecase/chat/test_durable_action_binding.py's _target() helper so
    this proof exercises the same production admission path against realistic fixtures,
    not a synthetic shortcut.
    """
    uow = StubUnitOfWork()
    session_id: SessionId = uuid.uuid4()
    user_id: UserId = uuid.uuid4()
    await uow.chat_session_command.create_session(
        ChatSession(id=session_id, user_id=user_id, title="order-proof", revision=2)
    )
    _root_message, root_id = await _message(uow, session_id, user_id, MessageRole.USER, None)
    _parent_message, parent_id = await _message(uow, session_id, user_id, MessageRole.ASSISTANT, root_id)
    source_user, source_user_id = await _message(uow, session_id, user_id, MessageRole.USER, parent_id)
    source_assistant, source_assistant_id = await _message(
        uow, session_id, user_id, MessageRole.ASSISTANT, source_user_id
    )
    # Not persisted: SEND/EDIT_SUBMIT/RESEND treat this as the new message the request
    # itself will persist. Pre-saving it would make admission replay-detect it as
    # already-existing and skip the revision bump, breaking the fixture's opened_revision.
    new_user_id: MessageId = uuid.uuid4()
    new_user = ChatMessage(
        id=new_user_id,
        session_id=session_id,
        user_id=user_id,
        role=MessageRole.USER,
        parts=[TextPart(type=ContentPartType.TEXT, text="new")],
        parent_chat_message_id=parent_id,
        created_at=datetime.now(UTC),
    )
    new_assistant: MessageId = uuid.uuid4()

    fallback_message_id = new_user_id
    if kind is DurableActionKind.SEND:
        target: DurableActionTarget = SendActionTarget(
            action_kind=kind,
            user_message_id=new_user_id,
            parent_message_id=parent_id,
            assistant_message_id=new_assistant,
        )
        request_message = new_user
        opened_revision = make_session_revision(3)
    elif kind is DurableActionKind.EDIT_SUBMIT:
        target = EditSubmitActionTarget(
            action_kind=kind,
            source_user_message_id=source_user_id,
            edited_user_message_id=new_user_id,
            parent_message_id=parent_id,
            assistant_message_id=new_assistant,
        )
        request_message = new_user
        opened_revision = make_session_revision(3)
    elif kind is DurableActionKind.RESEND:
        target = ResendActionTarget(
            action_kind=kind,
            source_user_message_id=source_user_id,
            resent_user_message_id=new_user_id,
            parent_message_id=parent_id,
            assistant_message_id=new_assistant,
        )
        request_message = new_user
        opened_revision = make_session_revision(3)
    elif kind is DurableActionKind.REGENERATE:
        target = RegenerateActionTarget(
            action_kind=kind,
            source_assistant_message_id=source_assistant_id,
            parent_user_message_id=source_user_id,
            assistant_message_id=new_assistant,
        )
        request_message = source_user
        opened_revision = make_session_revision(2)
    else:
        target = ContinueActionTarget(
            action_kind=kind,
            source_assistant_message_id=source_assistant_id,
            parent_message_id=source_user_id,
            assistant_message_id=new_assistant,
            delete_source=False,
        )
        request_message = source_assistant
        opened_revision = make_session_revision(2)
        fallback_message_id = source_assistant_id

    action_id: ActionId = uuid.uuid4()
    request_correlation_id: RequestCorrelationId = uuid.uuid4()
    durable = uow.durable_action
    durable.actions[action_id] = DurableActionRecord(
        action_id=action_id,
        request_correlation_id=request_correlation_id,
        session_id=session_id,
        user_id=user_id,
        kind=kind,
        effect=ACTION_EFFECT_BY_KIND[kind],
        target=target,
        target_digest=durable_action_target_digest(target),
        assistant_message_id=new_assistant,
        base_revision=make_session_revision(2),
        opened_revision=opened_revision,
        fallback_selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
        fallback_message_id=fallback_message_id,
        state=DurableActionState.OPEN,
        claim_deadline=durable.db_now + timedelta(seconds=10),
        claim_owner_id=None,
        fence=None,
        lease_deadline=None,
        stop_requested_at=None,
        terminal_result=None,
        write_epoch_id=None,
    )
    durable.settlements[session_id] = SessionSettlementRecord(
        session_id=session_id,
        status=RuntimeHistoryStatus.UNSETTLED,
        settled_revision=None,
        settlement_generation=make_settlement_generation(1),
        selection_kind=None,
        selected_message_id=None,
        settled_action_id=None,
        updated_at=durable.db_now,
    )

    return _KindFixture(
        uow=uow,
        session_id=session_id,
        user_id=user_id,
        target=target,
        request_message=request_message,
        action_id=action_id,
        request_correlation_id=request_correlation_id,
    )


async def _open_send_family(
    kind: DurableActionKind, effects: list[str]
) -> tuple[AsyncGenerator[ChatStreamEvent], _KindFixture]:
    fixture = await _build_fixture(kind)
    provider = _typed_effect_provider(effects)
    registry = make_typed_double(ProviderRegistryInterface, resolve_async=_StaticRegistry(provider).resolve_async)
    usecase = SendChatMessageUseCase(
        uow=fixture.uow,
        storage=make_typed_double(MediaStorageInterface, get=_NullStorage().get),
        provider_registry=registry,
        media_settings=MediaSettings(),
        abort_persist_timeout_seconds=5,
    )
    response = await usecase.execute(
        SendChatMessageUseCaseRequest(
            session_id=fixture.session_id,
            message=fixture.request_message,
            user_id=fixture.user_id,
            model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
            params=ChatParams(),
            assistant_message_id=fixture.target.assistant_message_id,
            expected_revision=make_session_revision(2),
            capabilities=ModelCapabilities(),
            action_kind=kind,
            action_id=fixture.action_id,
            request_correlation_id=fixture.request_correlation_id,
            target=fixture.target,
            chat_prompt_config=None,
        )
    )
    return response.completion, fixture


async def _open_continue(effects: list[str]) -> tuple[AsyncGenerator[ChatStreamEvent], _KindFixture]:
    fixture = await _build_fixture(DurableActionKind.CONTINUE)
    provider = _typed_effect_provider(effects)
    registry = make_typed_double(ProviderRegistryInterface, resolve_async=_StaticRegistry(provider).resolve_async)
    usecase = ContinueAssistantMessageUseCase(
        uow=fixture.uow,
        storage=make_typed_double(MediaStorageInterface, get=_NullStorage().get),
        provider_registry=registry,
        media_settings=MediaSettings(),
        abort_persist_timeout_seconds=5,
    )
    target = fixture.target
    assert isinstance(target, ContinueActionTarget)
    response = await usecase.execute(
        ContinueAssistantMessageUseCaseRequest(
            session_id=fixture.session_id,
            source_message_id=target.source_assistant_message_id,
            assistant_message_id=target.assistant_message_id,
            user_id=fixture.user_id,
            expected_revision=make_session_revision(2),
            model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
            params=ChatParams(),
            capabilities=ModelCapabilities(),
            action_id=fixture.action_id,
            request_correlation_id=fixture.request_correlation_id,
            target=target,
            chat_prompt_config=None,
        )
    )
    return response.completion, fixture


async def _open_persisting_continue(effects: list[str]) -> tuple[AsyncGenerator[ChatStreamEvent], _KindFixture]:
    fixture = await _build_fixture(DurableActionKind.CONTINUE)
    provider = _typed_effect_provider(
        effects,
        stream_chunks=(
            'data: {"choices":[{"delta":{"content":" suffix"},"finish_reason":null}]}\n\n',
            "data: [DONE]\n\n",
        ),
    )
    registry = make_typed_double(ProviderRegistryInterface, resolve_async=_StaticRegistry(provider).resolve_async)
    usecase = ContinueAssistantMessageUseCase(
        uow=fixture.uow,
        storage=make_typed_double(MediaStorageInterface, get=_NullStorage().get),
        provider_registry=registry,
        media_settings=MediaSettings(),
        abort_persist_timeout_seconds=5,
    )
    target = fixture.target
    assert isinstance(target, ContinueActionTarget)
    response = await usecase.execute(
        ContinueAssistantMessageUseCaseRequest(
            session_id=fixture.session_id,
            source_message_id=target.source_assistant_message_id,
            assistant_message_id=target.assistant_message_id,
            user_id=fixture.user_id,
            expected_revision=make_session_revision(2),
            model_identifier=ModelIdentifier.parse("openai/gpt-4o"),
            params=ChatParams(),
            capabilities=ModelCapabilities(),
            action_id=fixture.action_id,
            request_correlation_id=fixture.request_correlation_id,
            target=target,
            chat_prompt_config=None,
        )
    )
    return response.completion, fixture


async def _open_action_stream(
    kind: DurableActionKind,
    effects: list[str],
) -> tuple[AsyncGenerator[ChatStreamEvent], _KindFixture]:
    if kind is DurableActionKind.CONTINUE:
        return await _open_continue(effects)
    return await _open_send_family(kind, effects)


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", ALL_DURABLE_ACTION_KINDS)
async def test_control_frame_precedes_provider_acquisition_for_every_action_kind(
    kind: DurableActionKind,
) -> None:
    """stream.provider-after-control: the control frame is the first chunk, always before acquisition."""
    effects: list[str] = []
    completion, _fixture = await _open_action_stream(kind, effects)

    try:
        first_chunk = await anext(completion)
        assert effects == []
        control_frame = json.loads(serialize_chat_stream_event(first_chunk).removeprefix("data: ").strip())
        assert control_frame["action_kind"] == kind.value

        await anext(completion)
        assert effects == ["provider_acquisition"]
        async for _chunk in completion:
            pass
        assert effects == ["provider_acquisition"]
    finally:
        await completion.aclose()


@pytest.mark.asyncio
async def test_durable_continue_finalization_emits_saved_proof_metadata() -> None:
    effects: list[str] = []
    completion, fixture = await _open_persisting_continue(effects)

    chunks = [chunk async for chunk in completion]

    metadata_payloads = [
        json.loads(serialize_chat_stream_event(chunk).removeprefix("data: ").strip())
        for chunk in chunks
        if serialize_chat_stream_event(chunk).startswith('data: {"type": "metadata"')
    ]
    assert metadata_payloads
    final_metadata = metadata_payloads[-1]
    assert final_metadata["session_revision"] == 3
    assert "continuation_message_persist" in final_metadata["evidence_by_step"]
    assert isinstance(fixture.target, ContinueActionTarget)
    assert final_metadata["persisted_message"]["id"] == str(fixture.target.assistant_message_id)


@pytest.mark.asyncio
@pytest.mark.parametrize("kind", (DurableActionKind.SEND, DurableActionKind.CONTINUE))
async def test_control_frame_departure_before_provider_keeps_provider_resource_unstarted(
    kind: DurableActionKind,
) -> None:
    """stream.provider-after-control: closing after control frame does not acquire the provider."""
    effects: list[str] = []
    completion, fixture = await _open_action_stream(kind, effects)

    first_chunk = await anext(completion)
    control_frame = json.loads(serialize_chat_stream_event(first_chunk).removeprefix("data: ").strip())
    assert control_frame["action_kind"] == kind.value
    assert effects == []

    await completion.aclose()

    durable = fixture.uow.durable_action
    action = durable.actions[fixture.action_id]
    assert effects == []
    assert action.state == DurableActionState.CLOSED
    assert action.terminal_result == {"status": "stopped", "partial": False}
