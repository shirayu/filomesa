"""Tests for GetChatHistoryUseCase."""

import uuid
from datetime import UTC, datetime

import pytest

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.codes import ChatErrorCode, WorkflowControl
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.durable_action_contract import SendActionTarget
from filomesa.domain.value_objects.durable_action_state import DurableActionRecord, SessionSettlementRecord
from filomesa.domain.value_objects.durable_runtime_contract import (
    DurableActionKind,
    DurableActionState,
    RuntimeHistoryStatus,
    RuntimeSelectionKind,
    SettlementEffect,
)
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.workflow_definition_models import WorkflowStepType, WorkflowTriggerType
from filomesa.domain.value_objects.workflow_execution_history_models import (
    WorkflowExecutionRecord,
    WorkflowExecutionStatus,
    WorkflowExecutionStepRecord,
)
from filomesa.usecase.chat.get_chat_history import (
    GetChatHistoryUseCase,
    GetChatHistoryUseCaseRequest,
    GetChatHistoryUseCaseResponse,
)
from tests.factories import (
    make_action_fence,
    make_settlement_generation,
)
from tests.unit.stubs.message_factory import make_text_message
from tests.unit.stubs.unit_of_work import StubUnitOfWork


def _settle_for_export(
    uow: StubUnitOfWork,
    session: ChatSession,
    selected_message_id: uuid.UUID | None,
) -> None:
    durable = uow.durable_action
    selection_kind = (
        RuntimeSelectionKind.SELECTED_LEAF if selected_message_id is not None else RuntimeSelectionKind.EMPTY
    )
    durable.settlements[session.id] = SessionSettlementRecord(
        session_id=session.id,
        status=RuntimeHistoryStatus.SETTLED,
        settled_revision=session.revision,
        settlement_generation=make_settlement_generation(2),
        selection_kind=selection_kind,
        selected_message_id=selected_message_id,
        settled_action_id=None,
        updated_at=datetime.now(UTC),
    )


class TestGetChatHistoryUseCase:
    """Test cases for GetChatHistoryUseCase."""

    @pytest.fixture
    def uow(self) -> StubUnitOfWork:
        """Create stub unit of work."""
        return StubUnitOfWork()

    @pytest.fixture
    def use_case(self, uow: StubUnitOfWork) -> GetChatHistoryUseCase:
        """Create GetChatHistoryUseCase instance."""
        return GetChatHistoryUseCase(
            uow=uow,
        )

    @pytest.fixture
    def user_id(self) -> uuid.UUID:
        """Sample user ID."""
        return uuid.uuid4()

    @pytest.fixture
    def session_id(self) -> uuid.UUID:
        """Sample session ID."""
        return uuid.uuid4()

    @pytest.fixture
    def sample_messages(self, session_id: uuid.UUID, user_id: uuid.UUID) -> list[ChatMessage]:
        """Sample chat messages."""
        m1 = make_text_message(
            MessageRole.USER, "Hello", message_id=uuid.uuid4(), session_id=session_id, user_id=user_id
        )
        m1.created_at = datetime.now(UTC)
        m2 = make_text_message(
            MessageRole.ASSISTANT, "Hi there!", message_id=uuid.uuid4(), session_id=session_id, user_id=user_id
        )
        m2.created_at = datetime.now(UTC)
        return [m1, m2]

    @pytest.mark.asyncio
    async def test_get_chat_history_success(
        self,
        use_case: GetChatHistoryUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        sample_session: ChatSession,
        sample_messages: list[ChatMessage],
    ) -> None:
        """Test successful chat history retrieval."""
        # Setup - add session and messages to stub repository
        await uow.chat_session_command.create_session(sample_session)
        for message in sample_messages:
            await uow.chat_message_command.add_session_message(session_id, message)
        _settle_for_export(uow, sample_session, sample_messages[-1].id)

        request = GetChatHistoryUseCaseRequest(session_id=session_id, user_id=user_id)

        # Execute
        result = await use_case.execute(request)

        # Verify
        assert isinstance(result, GetChatHistoryUseCaseResponse)
        assert result.session.id == session_id
        assert len(result.messages) == 2
        assert result.total_count == 2
        assert result.messages[0].text_content == "Hello"
        assert result.messages[1].text_content == "Hi there!"

    @pytest.mark.asyncio
    async def test_get_chat_history_total_count_is_filtered_before_pagination(
        self,
        use_case: GetChatHistoryUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        sample_session: ChatSession,
    ) -> None:
        """Total count covers the active path before offset/limit slicing."""
        await uow.chat_session_command.create_session(sample_session)
        root_id = uuid.uuid4()
        selected_leaf_id = uuid.uuid4()
        other_leaf_id = uuid.uuid4()
        root = make_text_message(MessageRole.USER, "root", message_id=root_id, session_id=session_id, user_id=user_id)
        selected_leaf = make_text_message(
            MessageRole.ASSISTANT,
            "selected",
            message_id=selected_leaf_id,
            session_id=session_id,
            user_id=user_id,
        )
        selected_leaf.parent_chat_message_id = root_id
        other_leaf = make_text_message(
            MessageRole.ASSISTANT,
            "other",
            message_id=other_leaf_id,
            session_id=session_id,
            user_id=user_id,
        )
        other_leaf.parent_chat_message_id = root_id
        for message in (root, selected_leaf, other_leaf):
            await uow.chat_message_command.add_session_message(session_id, message)
        _settle_for_export(uow, sample_session, selected_leaf_id)

        result = await use_case.execute(
            GetChatHistoryUseCaseRequest(
                session_id=session_id,
                user_id=user_id,
                offset=1,
                limit=1,
                active_message_id=selected_leaf_id,
            )
        )

        assert result.total_count == 2
        assert [message.id for message in result.messages] == [selected_leaf_id]

    @pytest.mark.asyncio
    async def test_portable_export_rejects_unsettled_runtime_history(
        self,
        use_case: GetChatHistoryUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        sample_session: ChatSession,
        sample_messages: list[ChatMessage],
    ) -> None:
        """Portable export must not be generated from raw messages while runtime history is unsettled."""
        await uow.chat_session_command.create_session(sample_session)
        for message in sample_messages:
            await uow.chat_message_command.add_session_message(session_id, message)
        durable = uow.durable_action
        durable.settlements[session_id] = SessionSettlementRecord(
            session_id=session_id,
            status=RuntimeHistoryStatus.UNSETTLED,
            settled_revision=None,
            settlement_generation=make_settlement_generation(1),
            selection_kind=None,
            selected_message_id=None,
            settled_action_id=None,
            updated_at=datetime.now(UTC),
        )

        with pytest.raises(AppException, match="canonical-history-required"):
            await use_case.execute(GetChatHistoryUseCaseRequest(session_id=session_id, user_id=user_id))

    @pytest.mark.asyncio
    async def test_portable_export_rejects_active_action_even_with_settled_header(
        self,
        use_case: GetChatHistoryUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        sample_session: ChatSession,
        sample_messages: list[ChatMessage],
    ) -> None:
        """Portable export must not bypass active durable action checks."""
        await uow.chat_session_command.create_session(sample_session)
        for message in sample_messages:
            await uow.chat_message_command.add_session_message(session_id, message)
        selected_message_id = sample_messages[-1].id
        assert selected_message_id is not None
        durable = uow.durable_action
        durable.settlements[session_id] = SessionSettlementRecord(
            session_id=session_id,
            status=RuntimeHistoryStatus.SETTLED,
            settled_revision=sample_session.revision,
            settlement_generation=make_settlement_generation(2),
            selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
            selected_message_id=selected_message_id,
            settled_action_id=None,
            updated_at=datetime.now(UTC),
        )
        action_id = uuid.uuid4()
        durable.actions[action_id] = DurableActionRecord(
            action_id=action_id,
            request_correlation_id=uuid.uuid4(),
            session_id=session_id,
            user_id=user_id,
            kind=DurableActionKind.SEND,
            effect=SettlementEffect.HISTORY_BLOCKING,
            target=SendActionTarget(
                action_kind=DurableActionKind.SEND,
                user_message_id=sample_messages[0].id or uuid.uuid4(),
                parent_message_id=None,
                assistant_message_id=selected_message_id,
            ),
            target_digest="a" * 64,
            assistant_message_id=selected_message_id,
            base_revision=sample_session.revision,
            opened_revision=sample_session.revision + 1,
            fallback_selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
            fallback_message_id=selected_message_id,
            state=DurableActionState.CLAIMED,
            claim_deadline=datetime.now(UTC),
            claim_owner_id=uuid.uuid4(),
            fence=make_action_fence(1),
            lease_deadline=datetime.now(UTC),
            stop_requested_at=None,
            terminal_result=None,
            write_epoch_id=uuid.uuid4(),
        )

        with pytest.raises(AppException, match="canonical-history-required"):
            await use_case.execute(GetChatHistoryUseCaseRequest(session_id=session_id, user_id=user_id))

    @pytest.mark.asyncio
    async def test_portable_export_rejects_invalid_runtime_topology(
        self,
        use_case: GetChatHistoryUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        sample_session: ChatSession,
    ) -> None:
        """Portable export must inherit runtime topology validation."""
        await uow.chat_session_command.create_session(sample_session)
        root_id = uuid.uuid4()
        child_id = uuid.uuid4()
        root = make_text_message(MessageRole.USER, "root", message_id=root_id, session_id=session_id, user_id=user_id)
        child = make_text_message(
            MessageRole.ASSISTANT,
            "child",
            message_id=child_id,
            session_id=session_id,
            user_id=user_id,
        )
        child.parent_chat_message_id = root_id
        await uow.chat_message_command.add_session_message(session_id, root)
        await uow.chat_message_command.add_session_message(session_id, child)
        durable = uow.durable_action
        durable.settlements[session_id] = SessionSettlementRecord(
            session_id=session_id,
            status=RuntimeHistoryStatus.SETTLED,
            settled_revision=sample_session.revision,
            settlement_generation=make_settlement_generation(2),
            selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
            selected_message_id=root_id,
            settled_action_id=None,
            updated_at=datetime.now(UTC),
        )

        with pytest.raises(AppException, match="not a leaf"):
            await use_case.execute(GetChatHistoryUseCaseRequest(session_id=session_id, user_id=user_id))

    @pytest.mark.asyncio
    async def test_get_chat_history_session_not_found(
        self,
        use_case: GetChatHistoryUseCase,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
    ) -> None:
        """Test chat history retrieval when session not found."""
        # Setup - no session in repository
        request = GetChatHistoryUseCaseRequest(session_id=session_id, user_id=user_id)

        # Execute and verify
        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        assert exc_info.value.error_code == ChatErrorCode.SESSION_NOT_FOUND

    @pytest.mark.asyncio
    async def test_get_chat_history_access_denied(
        self,
        use_case: GetChatHistoryUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        sample_session: ChatSession,
    ) -> None:
        """Test chat history retrieval when user doesn't have access."""
        # Setup
        await uow.chat_session_command.create_session(sample_session)

        other_user_id = uuid.uuid4()
        request = GetChatHistoryUseCaseRequest(session_id=session_id, user_id=other_user_id)

        # Execute and verify
        with pytest.raises(AppException) as exc_info:
            await use_case.execute(request)

        assert exc_info.value.error_code == ChatErrorCode.SESSION_NOT_FOUND

    @pytest.mark.asyncio
    async def test_get_chat_history_returns_flat_format(
        self,
        use_case: GetChatHistoryUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        sample_session: ChatSession,
    ) -> None:
        """Test chat history returns flat format with parent_chat_message_id."""
        # Setup - create message tree
        await uow.chat_session_command.create_session(sample_session)

        msg1_id = uuid.uuid4()
        msg2_id = uuid.uuid4()
        msg3_id = uuid.uuid4()

        msg1 = make_text_message(MessageRole.USER, "Hello", message_id=msg1_id, session_id=session_id, user_id=user_id)
        msg1.created_at = datetime.now(UTC)
        msg2 = make_text_message(
            MessageRole.ASSISTANT, "Hi there!", message_id=msg2_id, session_id=session_id, user_id=user_id
        )
        msg2.parent_chat_message_id = msg1_id
        msg2.created_at = datetime.now(UTC)
        msg3 = make_text_message(
            MessageRole.USER, "How are you?", message_id=msg3_id, session_id=session_id, user_id=user_id
        )
        msg3.parent_chat_message_id = msg2_id
        msg3.created_at = datetime.now(UTC)

        await uow.chat_message_command.add_session_message(session_id, msg1)
        await uow.chat_message_command.add_session_message(session_id, msg2)
        await uow.chat_message_command.add_session_message(session_id, msg3)
        _settle_for_export(uow, sample_session, msg3_id)

        request = GetChatHistoryUseCaseRequest(session_id=session_id, user_id=user_id)

        # Execute
        result = await use_case.execute(request)

        # Verify - messages are in flat format
        assert len(result.messages) == 3
        assert result.messages[0].id == msg1_id
        assert result.messages[0].parent_chat_message_id is None
        assert result.messages[1].id == msg2_id
        assert result.messages[1].parent_chat_message_id == msg1_id
        assert result.messages[2].id == msg3_id
        assert result.messages[2].parent_chat_message_id == msg2_id

    @pytest.mark.asyncio
    async def test_get_chat_history_preserves_all_data(
        self,
        use_case: GetChatHistoryUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        sample_session: ChatSession,
    ) -> None:
        """Test that all message and session data is preserved."""
        # Setup
        await uow.chat_session_command.create_session(sample_session)

        from filomesa.domain.value_objects.generation_record import (
            GenerationRequestSnapshot,
            GenerationResult,
            TokenUsage,
        )

        msg_id = uuid.uuid4()
        message = make_text_message(
            MessageRole.ASSISTANT, "Test message", message_id=msg_id, session_id=session_id, user_id=user_id
        )
        message.generation_request = GenerationRequestSnapshot(model="gpt-4")
        message.generation_result = GenerationResult(
            token_usage=TokenUsage(total_tokens=100, completion_tokens=50, prompt_tokens=50)
        )
        message.created_at = datetime.now(UTC)
        await uow.chat_message_command.add_session_message(session_id, message)
        _settle_for_export(uow, sample_session, msg_id)

        request = GetChatHistoryUseCaseRequest(session_id=session_id, user_id=user_id)

        # Execute
        result = await use_case.execute(request)

        # Verify all fields are preserved
        assert result.session.id == session_id
        assert result.session.title == "Test Session"
        assert len(result.messages) == 1
        assert result.messages[0].generation_request is not None
        assert result.messages[0].generation_request.model == "gpt-4"
        assert result.messages[0].generation_result is not None
        assert result.messages[0].generation_result.token_usage is not None
        assert result.messages[0].generation_result.token_usage.total_tokens == 100

    @pytest.mark.asyncio
    async def test_get_chat_history_includes_workflow_execution_history(
        self,
        use_case: GetChatHistoryUseCase,
        uow: StubUnitOfWork,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
        sample_session: ChatSession,
    ) -> None:
        """Test chat history returns workflow execution history alongside messages."""
        await uow.chat_session_command.create_session(sample_session)

        execution_record = WorkflowExecutionRecord(
            execution_id="exec-1",
            session_id=session_id,
            run_id="run-1",
            workflow_id=uuid.uuid4(),
            event_id="event-1",
            trigger=WorkflowTriggerType.CHAT_STREAM_FINISHED,
            emission_index=0,
            status=WorkflowExecutionStatus.COMPLETED,
            started_at=datetime.now(UTC),
            ended_at=datetime.now(UTC),
            summary={"ok": True},
        )
        step_record = WorkflowExecutionStepRecord(
            execution_id="exec-1",
            step_index=0,
            step_id="step-1",
            step_type=WorkflowStepType.SET_VAR,
            control=WorkflowControl.CONTINUE,
            started_at=datetime.now(UTC),
            ended_at=datetime.now(UTC),
        )
        await uow.workflow_execution_command.append_execution(user_id, execution_record, [step_record])
        _settle_for_export(uow, sample_session, None)

        result = await use_case.execute(GetChatHistoryUseCaseRequest(session_id=session_id, user_id=user_id))

        assert len(result.workflow_execution_entries) == 1
        assert result.workflow_execution_entries[0].execution_record.execution_id == "exec-1"
        assert result.workflow_execution_entries[0].step_records[0].step_id == "step-1"
        assert result.workflow_execution_next_cursor is None
