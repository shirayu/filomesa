"""Tests for portable chat export endpoint."""

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest
from fastapi import Response

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.entities.user import User
from filomesa.domain.errors.codes import WorkflowControl
from filomesa.domain.value_objects.chat_session import ChatSession
from filomesa.domain.value_objects.generation_record import GenerationRequestSnapshot, GenerationResult, TokenUsage
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.domain.value_objects.user_setting_enums import ChatExportFormat
from filomesa.domain.value_objects.workflow_definition_models import WorkflowStepType, WorkflowTriggerType
from filomesa.domain.value_objects.workflow_execution_history_models import (
    WorkflowExecutionRecord,
    WorkflowExecutionStatus,
    WorkflowExecutionStepRecord,
)
from filomesa.presentation.api.chat_sessions_detail import export_chat_session
from filomesa.presentation.schemas.export import ChatPortableDocument
from filomesa.presentation.toml_export import format_toml_with_multiline_strings
from filomesa.usecase.chat.get_chat_history import (
    GetChatHistoryUseCase,
    GetChatHistoryUseCaseResponse,
)
from filomesa.usecase.common.workflow_execution_models import WorkflowExecutionLogEntry
from tests.unit.stubs.message_factory import make_text_message


class TestExportChatSessionEndpoint:
    """Tests for export_chat_session endpoint."""

    @pytest.fixture
    def mock_get_chat_history_usecase(self) -> AsyncMock:
        """Mock GetChatHistoryUseCase."""
        return AsyncMock(spec=GetChatHistoryUseCase)

    @pytest.fixture
    def sample_session(self, sample_user: User) -> ChatSession:
        """Sample chat session."""
        now = datetime.now(UTC)
        assert sample_user.id is not None
        return ChatSession(
            id=uuid.uuid4(),
            user_id=sample_user.id,
            title="Important session",
            created_at=now,
            last_activity=now,
        )

    @pytest.fixture
    def sample_messages(self, sample_session: ChatSession, sample_user: User) -> list[ChatMessage]:
        """Sample chat messages for the history response."""
        assert sample_user.id is not None
        m1 = make_text_message(
            MessageRole.USER, "Hello", message_id=uuid.uuid4(), session_id=sample_session.id, user_id=sample_user.id
        )
        m1.generation_request = GenerationRequestSnapshot(model="mixtral")
        m1.generation_result = GenerationResult(token_usage=TokenUsage(total_tokens=42))
        m1.created_at = datetime.now(UTC)
        m2 = make_text_message(
            MessageRole.ASSISTANT,
            "Hi there!",
            message_id=uuid.uuid4(),
            session_id=sample_session.id,
            user_id=sample_user.id,
        )
        m2.generation_request = GenerationRequestSnapshot(model="mixtral")
        m2.generation_result = GenerationResult(token_usage=TokenUsage(total_tokens=12))
        m2.created_at = datetime.now(UTC)
        return [m1, m2]

    @pytest.mark.asyncio
    async def test_export_chat_session_builds_portable_document(
        self,
        mock_get_chat_history_usecase: AsyncMock,
        sample_user: User,
        sample_session: ChatSession,
        sample_messages: list[ChatMessage],
    ) -> None:
        """Verify chat history response contains mapped session and messages."""
        exported_at = datetime.now(UTC)
        mock_get_chat_history_usecase.execute.return_value = GetChatHistoryUseCaseResponse(
            media_part_metadata={},
            exported_at=exported_at,
            session=sample_session,
            messages=sample_messages,
            total_count=42,
            workflow_execution_entries=[
                WorkflowExecutionLogEntry(
                    execution_record=WorkflowExecutionRecord(
                        execution_id="exec-1",
                        session_id=sample_session.id,
                        run_id="run-1",
                        workflow_id=uuid.uuid4(),
                        event_id="event-1",
                        trigger=WorkflowTriggerType.CHAT_STREAM_FINISHED,
                        emission_index=0,
                        status=WorkflowExecutionStatus.COMPLETED,
                        started_at=datetime.now(UTC),
                        ended_at=datetime.now(UTC),
                        summary={"ok": True},
                    ),
                    step_records=[
                        WorkflowExecutionStepRecord(
                            execution_id="exec-1",
                            step_index=0,
                            step_id="step-1",
                            step_type=WorkflowStepType.SET_VAR,
                            control=WorkflowControl.CONTINUE,
                            started_at=datetime.now(UTC),
                            ended_at=datetime.now(UTC),
                        )
                    ],
                )
            ],
            workflow_execution_next_cursor="cursor-1",
        )

        response = await export_chat_session(
            session_id=sample_session.id,
            offset=5,
            limit=10,
            order="desc",
            current_user=sample_user,
            usecase=mock_get_chat_history_usecase,
        )

        assert isinstance(response, ChatPortableDocument)
        assert response.export_info.exported_at == exported_at
        assert response.export_info.format_version == "5.0"
        assert response.session is not None
        assert response.session.id == sample_session.id
        assert len(response.messages) == 2
        assert response.total_count == 42
        assert len(response.workflow_execution_history.entries) == 1
        assert response.workflow_execution_history.next_cursor == "cursor-1"
        assert response.messages[0].parts == sample_messages[0].parts
        assert response.messages[0].generation_request == sample_messages[0].generation_request
        assert response.messages[0].generation_result == sample_messages[0].generation_result
        mock_get_chat_history_usecase.execute.assert_awaited_once()
        usecase_request = mock_get_chat_history_usecase.execute.await_args[0][0]
        assert usecase_request.session_id == sample_session.id
        assert usecase_request.user_id == sample_user.id
        assert usecase_request.offset == 5
        assert usecase_request.limit == 10
        assert usecase_request.order == "desc"

    @pytest.mark.asyncio
    async def test_export_chat_session_default_format_is_unchanged_json_document(
        self,
        mock_get_chat_history_usecase: AsyncMock,
        sample_user: User,
        sample_session: ChatSession,
        sample_messages: list[ChatMessage],
    ) -> None:
        """Omitting the format query parameter must keep returning the JSON portable document."""
        mock_get_chat_history_usecase.execute.return_value = GetChatHistoryUseCaseResponse(
            media_part_metadata={},
            exported_at=datetime.now(UTC),
            session=sample_session,
            messages=sample_messages,
            total_count=len(sample_messages),
            workflow_execution_entries=[],
            workflow_execution_next_cursor=None,
        )

        response = await export_chat_session(
            session_id=sample_session.id,
            offset=0,
            limit=100,
            order="asc",
            current_user=sample_user,
            usecase=mock_get_chat_history_usecase,
        )

        assert isinstance(response, ChatPortableDocument)

    @pytest.mark.asyncio
    async def test_export_chat_session_toml_format_returns_toml_response(
        self,
        mock_get_chat_history_usecase: AsyncMock,
        sample_user: User,
        sample_session: ChatSession,
        sample_messages: list[ChatMessage],
    ) -> None:
        """format=toml must return a TOML string response instead of the JSON document."""
        exported_at = datetime.now(UTC)
        mock_get_chat_history_usecase.execute.return_value = GetChatHistoryUseCaseResponse(
            media_part_metadata={},
            exported_at=exported_at,
            session=sample_session,
            messages=sample_messages,
            total_count=len(sample_messages),
            workflow_execution_entries=[],
            workflow_execution_next_cursor=None,
        )

        response = await export_chat_session(
            session_id=sample_session.id,
            offset=0,
            limit=100,
            order="asc",
            current_user=sample_user,
            usecase=mock_get_chat_history_usecase,
            format=ChatExportFormat.TOML,
        )

        assert isinstance(response, Response)
        assert response.media_type == "application/toml"
        assert isinstance(response.body, bytes)
        toml_body = response.body.decode("utf-8")

        # Re-fetch the JSON document independently (same usecase call semantics) to build the
        # expected TOML from the production serializer applied to the actual response shape,
        # confirming the TOML path is not just an arbitrary string but the real document content.
        json_response = await export_chat_session(
            session_id=sample_session.id,
            offset=0,
            limit=100,
            order="asc",
            current_user=sample_user,
            usecase=mock_get_chat_history_usecase,
        )
        assert isinstance(json_response, ChatPortableDocument)
        expected_toml = format_toml_with_multiline_strings(json_response.model_dump(mode="json"))
        assert toml_body == expected_toml
        toml_request = mock_get_chat_history_usecase.execute.await_args_list[0][0][0]
        assert toml_request.offset == 0
        assert toml_request.limit is None
