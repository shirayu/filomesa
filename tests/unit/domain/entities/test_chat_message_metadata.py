"""Tests for ChatMessage metadata and parent message functionality."""

import uuid
from datetime import UTC, datetime

import pytest

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.value_objects.content_part import ContentPartType, ReasoningPart, TextPart
from filomesa.domain.value_objects.generation_record import (
    GenerationRequestSnapshot,
    GenerationResult,
    TokenUsage,
)
from filomesa.domain.value_objects.message_role import MessageRole
from tests.unit.stubs.message_factory import make_text_message


class TestChatMessageMetadata:
    """Test cases for ChatMessage metadata-related functionality."""

    @pytest.fixture
    def sample_user_id(self):
        return uuid.UUID("00000000-0000-0000-0000-000000000001")

    @pytest.fixture
    def sample_session_id(self) -> uuid.UUID:
        return uuid.UUID("00000000-0000-0000-0000-000000000002")

    class TestMetadata:
        def test_create_message_with_metadata(self, sample_user_id: uuid.UUID, sample_session_id: uuid.UUID) -> None:
            message = ChatMessage(
                id=uuid.uuid4(),
                role=MessageRole.USER,
                parts=[TextPart(type=ContentPartType.TEXT, text="Hello, how are you?")],
                session_id=sample_session_id,
                user_id=sample_user_id,
                generation_request=GenerationRequestSnapshot(model="gpt-4"),
                generation_result=GenerationResult(token_usage=TokenUsage(total_tokens=10)),
            )

            assert message.generation_request is not None
            assert message.generation_request.model == "gpt-4"
            assert message.get_model() == "gpt-4"
            assert message.get_tokens_used() == 10

        def test_create_message_without_metadata(self, sample_user_id: uuid.UUID, sample_session_id: uuid.UUID) -> None:
            message = make_text_message(
                MessageRole.USER, "Hello, how are you?", session_id=sample_session_id, user_id=sample_user_id
            )

            assert message.generation_request is None
            assert message.generation_result is None
            assert message.generation_telemetry is None

        def test_metadata_getters_without_metadata(
            self, sample_user_id: uuid.UUID, sample_session_id: uuid.UUID
        ) -> None:
            message = make_text_message(
                MessageRole.USER, "Hello, how are you?", session_id=sample_session_id, user_id=sample_user_id
            )

            assert message.generation_request is None
            assert message.get_model() is None
            assert message.get_tokens_used() is None

        def test_metadata_with_prompt_length(self, sample_user_id: uuid.UUID, sample_session_id: uuid.UUID) -> None:
            message = ChatMessage(
                id=uuid.uuid4(),
                role=MessageRole.ASSISTANT,
                parts=[TextPart(type=ContentPartType.TEXT, text="Response")],
                session_id=sample_session_id,
                user_id=sample_user_id,
                generation_request=GenerationRequestSnapshot(model="gpt-4", prompt_length=500),
                generation_result=GenerationResult(token_usage=TokenUsage(total_tokens=100)),
            )

            assert message.generation_request is not None
            assert message.generation_request.prompt_length == 500

    class TestParentChatMessage:
        def test_create_message_with_parent(self, sample_user_id: uuid.UUID, sample_session_id: uuid.UUID) -> None:
            parent_id = uuid.uuid4()
            msg_with_parent = ChatMessage(
                role=MessageRole.USER,
                parts=[TextPart(type=ContentPartType.TEXT, text="Hello")],
                parent_chat_message_id=parent_id,  # pyright: ignore[reportArgumentType]  # uuid.UUID accepted at runtime
                session_id=sample_session_id,
                user_id=sample_user_id,
            )

            assert msg_with_parent.parent_chat_message_id == parent_id

        def test_create_message_without_parent(self, sample_user_id: uuid.UUID, sample_session_id: uuid.UUID) -> None:
            message = make_text_message(MessageRole.USER, "Hello", session_id=sample_session_id, user_id=sample_user_id)

            assert message.parent_chat_message_id is None

    class TestComplexScenarios:
        def test_full_message_lifecycle(self, sample_user_id: uuid.UUID, sample_session_id: uuid.UUID) -> None:
            message = make_text_message(
                MessageRole.USER, "Test message", session_id=sample_session_id, user_id=sample_user_id
            )

            assert message.created_at is None
            assert message.is_user_message() is True
            assert message.belongs_to_user(sample_user_id) is True
            assert message.is_in_session(sample_session_id) is True

            message.mark_created()
            assert message.created_at is not None

        def test_conversation_thread(self, sample_user_id: uuid.UUID, sample_session_id: uuid.UUID) -> None:
            user_msg = make_text_message(
                MessageRole.USER,
                "Question",
                message_id=uuid.uuid4(),  # pyright: ignore[reportArgumentType]  # uuid.UUID accepted at runtime
                user_id=sample_user_id,
                session_id=sample_session_id,
            )

            assistant_msg = ChatMessage(
                role=MessageRole.ASSISTANT,
                parts=[TextPart(type=ContentPartType.TEXT, text="Answer")],
                user_id=sample_user_id,
                session_id=sample_session_id,
                parent_chat_message_id=user_msg.id,
            )

            assert assistant_msg.parent_chat_message_id == user_msg.id
            assert assistant_msg.is_in_session(sample_session_id)
            assert assistant_msg.belongs_to_user(sample_user_id)

        def test_message_with_full_metadata(self, sample_user_id: uuid.UUID, sample_session_id: uuid.UUID) -> None:
            message = ChatMessage(
                id=uuid.uuid4(),
                role=MessageRole.ASSISTANT,
                parts=[
                    TextPart(type=ContentPartType.TEXT, text="Complete response"),
                    ReasoningPart(type=ContentPartType.REASONING, thinking="detailed reasoning"),
                ],
                session_id=sample_session_id,
                user_id=sample_user_id,
                generation_request=GenerationRequestSnapshot(model="gpt-4"),
                generation_result=GenerationResult(token_usage=TokenUsage(total_tokens=25)),
                created_at=datetime.now(UTC),
            )

            assert message.has_tokens() is True
            assert message.is_assistant_message() is True
            assert message.generation_request is not None
            assert message.generation_request.model == "gpt-4"
            assert message.get_tokens_used() == 25
            assert not message.is_empty()
