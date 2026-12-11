"""Integration proofs for edit-submit durable action terminalization."""

import asyncio
import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest
from openai import AsyncOpenAI
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from filomesa.domain.value_objects.chat_params import ChatParams
from filomesa.domain.value_objects.chat_session import ChatSession, ChatSessionMetadata
from filomesa.domain.value_objects.durable_action_contract import EditSubmitActionTarget, SendActionTarget
from filomesa.domain.value_objects.durable_action_state import SessionSettlementRecord
from filomesa.domain.value_objects.durable_runtime_contract import (
    DurableActionKind,
    RuntimeHistoryStatus,
    RuntimeSelectionKind,
)
from filomesa.domain.value_objects.generation_record import FinishReason, GenerationResult
from filomesa.domain.value_objects.identifiers import MessageId, SessionId
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.model_identifier import ModelIdentifier
from filomesa.domain.value_objects.system_config import MediaSettings
from filomesa.domain.value_objects.user_role import UserRole
from filomesa.infrastructure.maintenance.supervisor import BackgroundTaskSupervisor
from filomesa.infrastructure.providers.openai_compatible import OpenAICompatibleProvider
from filomesa.infrastructure.services.chat_stream_registry_impl import InProcessChatStreamRegistry
from filomesa.presentation.streaming import serialize_chat_stream_event
from filomesa.usecase.chat.durable_send_admission import persist_initial_message_and_admit
from filomesa.usecase.chat.send_chat_message import SendChatMessageUseCase, SendChatMessageUseCaseRequest
from filomesa.usecase.chat.send_chat_message_persistence import persist_assistant_message
from tests.e2e.openai_mock_provider import E2EOpenAIProvider
from tests.factories import (
    make_session_revision,
)
from tests.integration.conftest import build_test_message
from tests.integration.runtime_write_test_utils import create_runtime_write_uow


@pytest.mark.asyncio
async def test_edit_submit_history_blocking_terminalizes_after_settled_send(
    integration_database_url: str,
) -> None:
    engine = create_async_engine(integration_database_url)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    setup = create_runtime_write_uow(sessions)
    async with setup:
        user = await setup.user.create_user(
            username=f"edit_submit_{uuid.uuid4().hex[:8]}",
            email=f"edit_submit_{uuid.uuid4().hex[:8]}@example.com",
            role=UserRole.USER,
        )
        assert user.id is not None
        now = await setup.durable_action.get_db_now()
        session_id: SessionId = uuid.uuid4()
        await setup.chat_session_command.create_session(
            ChatSession(
                id=session_id,
                user_id=user.id,
                title="edit-submit",
                created_at=now,
                last_activity=now,
                metadata=ChatSessionMetadata(message_count=0, models_used=None),
            )
        )
        await setup.commit()

    first_user_id: MessageId = uuid.uuid4()
    first_assistant_id: MessageId = uuid.uuid4()
    first_target = SendActionTarget(
        action_kind=DurableActionKind.SEND,
        user_message_id=first_user_id,
        parent_message_id=None,
        assistant_message_id=first_assistant_id,
    )
    first_admission = await persist_initial_message_and_admit(
        uow=create_runtime_write_uow(sessions),
        user_message=build_test_message(
            first_user_id,
            session_id,
            user.id,
            role=MessageRole.USER,
            content="original",
            created_at=now,
        ),
        session_id=session_id,
        user_id=user.id,
        message_id=first_user_id,
        expected_revision=make_session_revision(1),
        action_id=uuid.uuid4(),
        request_correlation_id=uuid.uuid4(),
        target=first_target,
    )
    await persist_assistant_message(
        uow=create_runtime_write_uow(sessions),
        session_id=session_id,
        user_id=user.id,
        message_id=first_assistant_id,
        parent_message_id=first_user_id,
        full_content="original answer",
        reasoning_content="",
        generation_request=None,
        generation_result=GenerationResult(finish_reason=FinishReason.STOP),
        generation_telemetry=None,
        expected_revision=first_admission.action.opened_revision,
        durable_action=first_admission.action,
    )

    edited_user_id: MessageId = uuid.uuid4()
    edited_assistant_id: MessageId = uuid.uuid4()
    edit_target = EditSubmitActionTarget(
        action_kind=DurableActionKind.EDIT_SUBMIT,
        source_user_message_id=first_user_id,
        edited_user_message_id=edited_user_id,
        parent_message_id=None,
        assistant_message_id=edited_assistant_id,
    )
    edited_user = build_test_message(
        edited_user_id,
        session_id,
        user.id,
        role=MessageRole.USER,
        content="edit replacement",
        created_at=now,
    )
    edited_user.edited_source_message_id = first_user_id
    edit_admission = await persist_initial_message_and_admit(
        uow=create_runtime_write_uow(sessions),
        user_message=edited_user,
        session_id=session_id,
        user_id=user.id,
        message_id=edited_user_id,
        expected_revision=make_session_revision(3),
        action_id=uuid.uuid4(),
        request_correlation_id=uuid.uuid4(),
        target=edit_target,
    )
    assert edit_admission.action.opened_revision == 4

    edited_assistant = await persist_assistant_message(
        uow=create_runtime_write_uow(sessions),
        session_id=session_id,
        user_id=user.id,
        message_id=edited_assistant_id,
        parent_message_id=edited_user_id,
        full_content="edited answer",
        reasoning_content="",
        generation_request=None,
        generation_result=GenerationResult(finish_reason=FinishReason.STOP),
        generation_telemetry=None,
        expected_revision=edit_admission.action.opened_revision,
        durable_action=edit_admission.action,
    )

    assert edited_assistant.session_revision == 5
    verify = create_runtime_write_uow(sessions)
    async with verify:
        settlement = await verify.durable_action.get_settlement(session_id)
        assert settlement is not None
        assert settlement.status == RuntimeHistoryStatus.SETTLED
        assert settlement.settled_revision == 5
        assert settlement.selection_kind == RuntimeSelectionKind.SELECTED_LEAF
        assert settlement.selected_message_id == edited_assistant_id
    await engine.dispose()


@pytest.mark.asyncio
async def test_edit_submit_stream_drains_to_persisted_metadata_and_settles(
    integration_database_url: str,
) -> None:
    engine = create_async_engine(integration_database_url)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    setup = create_runtime_write_uow(sessions)
    async with setup:
        user = await setup.user.create_user(
            username=f"edit_submit_stream_{uuid.uuid4().hex[:8]}",
            email=f"edit_submit_stream_{uuid.uuid4().hex[:8]}@example.com",
            role=UserRole.USER,
        )
        assert user.id is not None
        now = await setup.durable_action.get_db_now()
        session_id: SessionId = uuid.uuid4()
        await setup.chat_session_command.create_session(
            ChatSession(
                id=session_id,
                user_id=user.id,
                title="edit-submit stream",
                created_at=now,
                last_activity=now,
                metadata=ChatSessionMetadata(message_count=0, models_used=None),
            )
        )
        await setup.commit()

    first_user_id: MessageId = uuid.uuid4()
    first_assistant_id: MessageId = uuid.uuid4()
    first_target = SendActionTarget(
        action_kind=DurableActionKind.SEND,
        user_message_id=first_user_id,
        parent_message_id=None,
        assistant_message_id=first_assistant_id,
    )
    first_admission = await persist_initial_message_and_admit(
        uow=create_runtime_write_uow(sessions),
        user_message=build_test_message(
            first_user_id,
            session_id,
            user.id,
            role=MessageRole.USER,
            content="stream original",
            created_at=now,
        ),
        session_id=session_id,
        user_id=user.id,
        message_id=first_user_id,
        expected_revision=make_session_revision(1),
        action_id=uuid.uuid4(),
        request_correlation_id=uuid.uuid4(),
        target=first_target,
    )
    await persist_assistant_message(
        uow=create_runtime_write_uow(sessions),
        session_id=session_id,
        user_id=user.id,
        message_id=first_assistant_id,
        parent_message_id=first_user_id,
        full_content="stream original answer",
        reasoning_content="",
        generation_request=None,
        generation_result=GenerationResult(finish_reason=FinishReason.STOP),
        generation_telemetry=None,
        expected_revision=first_admission.action.opened_revision,
        durable_action=first_admission.action,
    )

    edited_user_id: MessageId = uuid.uuid4()
    edited_assistant_id: MessageId = uuid.uuid4()
    edit_target = EditSubmitActionTarget(
        action_kind=DurableActionKind.EDIT_SUBMIT,
        source_user_message_id=first_user_id,
        edited_user_message_id=edited_user_id,
        parent_message_id=None,
        assistant_message_id=edited_assistant_id,
    )
    edited_user = build_test_message(
        edited_user_id,
        session_id,
        user.id,
        role=MessageRole.USER,
        content="stream edited",
        created_at=now,
    )
    edited_user.edited_source_message_id = first_user_id

    mock_server = E2EOpenAIProvider(provider_id="e2e-close")
    mock_server.set_script("close edited", ["streamed edited answer"])
    mock_server.start()
    provider = OpenAICompatibleProvider(
        AsyncOpenAI(base_url=mock_server.base_url, api_key="e2e"),
        storage=None,
        stream_first_token_timeout_seconds=5,
        stream_inter_chunk_timeout_seconds=5,
    )
    provider_registry = MagicMock()
    provider_registry.resolve_identifier_async = AsyncMock(return_value=None)
    provider_registry.resolve_async = AsyncMock(return_value=provider)
    usecase = SendChatMessageUseCase(
        uow=create_runtime_write_uow(sessions),
        storage=MagicMock(),
        provider_registry=provider_registry,
        media_settings=MediaSettings(),
        abort_persist_timeout_seconds=5,
        stream_registry=InProcessChatStreamRegistry(),
        uow_factory=lambda: create_runtime_write_uow(sessions),
        background_task_supervisor=BackgroundTaskSupervisor(shutdown_grace_seconds=5),
    )

    try:
        response = await usecase.execute(
            SendChatMessageUseCaseRequest(
                session_id=session_id,
                user_id=user.id,
                message=edited_user,
                expected_revision=make_session_revision(3),
                action_id=uuid.uuid4(),
                request_correlation_id=uuid.uuid4(),
                target=edit_target,
                action_kind=DurableActionKind.EDIT_SUBMIT,
                assistant_message_id=edited_assistant_id,
                model_identifier=ModelIdentifier.parse(mock_server.wire_model_id),
                params=ChatParams(),
                chat_prompt_config=None,
            )
        )
        chunks = [chunk async for chunk in response.completion]
    finally:
        mock_server.stop()

    assert any("persisted_chat_message" in serialize_chat_stream_event(chunk) for chunk in chunks)
    settlement = await _wait_for_settled_selection(sessions, session_id)
    assert settlement.selected_message_id == edited_assistant_id
    await engine.dispose()


@pytest.mark.asyncio
async def test_edit_submit_stream_client_close_persists_partial_and_settles(
    integration_database_url: str,
) -> None:
    engine = create_async_engine(integration_database_url)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    setup = create_runtime_write_uow(sessions)
    async with setup:
        user = await setup.user.create_user(
            username=f"edit_submit_close_{uuid.uuid4().hex[:8]}",
            email=f"edit_submit_close_{uuid.uuid4().hex[:8]}@example.com",
            role=UserRole.USER,
        )
        assert user.id is not None
        now = await setup.durable_action.get_db_now()
        session_id: SessionId = uuid.uuid4()
        await setup.chat_session_command.create_session(
            ChatSession(
                id=session_id,
                user_id=user.id,
                title="edit-submit close",
                created_at=now,
                last_activity=now,
                metadata=ChatSessionMetadata(message_count=0, models_used=None),
            )
        )
        await setup.commit()

    first_user_id: MessageId = uuid.uuid4()
    first_assistant_id: MessageId = uuid.uuid4()
    first_target = SendActionTarget(
        action_kind=DurableActionKind.SEND,
        user_message_id=first_user_id,
        parent_message_id=None,
        assistant_message_id=first_assistant_id,
    )
    first_admission = await persist_initial_message_and_admit(
        uow=create_runtime_write_uow(sessions),
        user_message=build_test_message(
            first_user_id,
            session_id,
            user.id,
            role=MessageRole.USER,
            content="close original",
            created_at=now,
        ),
        session_id=session_id,
        user_id=user.id,
        message_id=first_user_id,
        expected_revision=make_session_revision(1),
        action_id=uuid.uuid4(),
        request_correlation_id=uuid.uuid4(),
        target=first_target,
    )
    await persist_assistant_message(
        uow=create_runtime_write_uow(sessions),
        session_id=session_id,
        user_id=user.id,
        message_id=first_assistant_id,
        parent_message_id=first_user_id,
        full_content="close original answer",
        reasoning_content="",
        generation_request=None,
        generation_result=GenerationResult(finish_reason=FinishReason.STOP),
        generation_telemetry=None,
        expected_revision=first_admission.action.opened_revision,
        durable_action=first_admission.action,
    )

    edited_user_id: MessageId = uuid.uuid4()
    edited_assistant_id: MessageId = uuid.uuid4()
    edit_target = EditSubmitActionTarget(
        action_kind=DurableActionKind.EDIT_SUBMIT,
        source_user_message_id=first_user_id,
        edited_user_message_id=edited_user_id,
        parent_message_id=None,
        assistant_message_id=edited_assistant_id,
    )
    edited_user = build_test_message(
        edited_user_id,
        session_id,
        user.id,
        role=MessageRole.USER,
        content="close edited",
        created_at=now,
    )
    edited_user.edited_source_message_id = first_user_id

    mock_server = E2EOpenAIProvider(provider_id="e2e-close")
    mock_server.set_script("close edited", ["streamed edited answer"])
    mock_server.start()
    provider = OpenAICompatibleProvider(
        AsyncOpenAI(base_url=mock_server.base_url, api_key="e2e"),
        storage=None,
        stream_first_token_timeout_seconds=5,
        stream_inter_chunk_timeout_seconds=5,
    )
    provider_registry = MagicMock()
    provider_registry.resolve_identifier_async = AsyncMock(return_value=None)
    provider_registry.resolve_async = AsyncMock(return_value=provider)
    usecase = SendChatMessageUseCase(
        uow=create_runtime_write_uow(sessions),
        storage=MagicMock(),
        provider_registry=provider_registry,
        media_settings=MediaSettings(),
        abort_persist_timeout_seconds=5,
        stream_registry=InProcessChatStreamRegistry(),
        uow_factory=lambda: create_runtime_write_uow(sessions),
        background_task_supervisor=BackgroundTaskSupervisor(shutdown_grace_seconds=5),
    )

    try:
        response = await usecase.execute(
            SendChatMessageUseCaseRequest(
                session_id=session_id,
                user_id=user.id,
                message=edited_user,
                expected_revision=make_session_revision(3),
                action_id=uuid.uuid4(),
                request_correlation_id=uuid.uuid4(),
                target=edit_target,
                action_kind=DurableActionKind.EDIT_SUBMIT,
                assistant_message_id=edited_assistant_id,
                model_identifier=ModelIdentifier.parse(mock_server.wire_model_id),
                params=ChatParams(),
                chat_prompt_config=None,
            )
        )
        control_chunk = await anext(response.completion)
        assert str(edited_assistant_id) in serialize_chat_stream_event(control_chunk)
        content_chunk = await anext(response.completion)
        assert "streamed edited answer" in serialize_chat_stream_event(content_chunk)

        await response.completion.aclose()
    finally:
        mock_server.stop()

    settlement = await _wait_for_settled_selection(sessions, session_id)
    assert settlement.selected_message_id == edited_assistant_id
    await engine.dispose()


async def _wait_for_settled_selection(
    sessions: async_sessionmaker[AsyncSession],
    session_id: SessionId,
) -> SessionSettlementRecord:
    settlement = None
    for _ in range(20):
        verify = create_runtime_write_uow(sessions)
        async with verify:
            settlement = await verify.durable_action.get_settlement(session_id)
            if settlement is not None and settlement.status == RuntimeHistoryStatus.SETTLED:
                break
        await asyncio.sleep(0.05)
    assert settlement is not None
    assert settlement.status == RuntimeHistoryStatus.SETTLED
    return settlement
