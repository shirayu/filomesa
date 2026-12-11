"""Tests for ChatMessage operations like token checks, session checks, and content validation."""

import uuid
from datetime import UTC, datetime

import pytest

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.content_part import (
    ContentPart,
    ContentPartType,
    ReasoningPart,
    TextAttachmentPart,
    TextPart,
)
from filomesa.domain.value_objects.generation_record import (
    GenerationRequestSnapshot,
    GenerationResult,
    TokenUsage,
)
from filomesa.domain.value_objects.message_role import MessageRole
from tests.unit.stubs.message_factory import make_text_message


class TestChatMessageOperations:
    @pytest.fixture
    def sample_user_id(self):
        return uuid.UUID("00000000-0000-0000-0000-000000000001")

    @pytest.fixture
    def sample_session_id(self) -> uuid.UUID:
        return uuid.UUID("00000000-0000-0000-0000-000000000002")

    @pytest.fixture
    def message_with_tokens(self, sample_user_id: uuid.UUID, sample_session_id: uuid.UUID) -> ChatMessage:
        return ChatMessage(
            id=uuid.uuid4(),
            role=MessageRole.USER,
            parts=[TextPart(type=ContentPartType.TEXT, text="Hello, how are you?")],
            generation_request=GenerationRequestSnapshot(model="gpt-4"),
            generation_result=GenerationResult(token_usage=TokenUsage(total_tokens=10)),
            session_id=sample_session_id,
            user_id=sample_user_id,
        )

    class TestHasTokens:
        def test_has_tokens_true(self, message_with_tokens: ChatMessage) -> None:
            assert message_with_tokens.has_tokens() is True

        def test_has_tokens_false_none(self, message_with_tokens: ChatMessage) -> None:
            if message_with_tokens.generation_result and message_with_tokens.generation_result.token_usage:
                message_with_tokens.generation_result.token_usage.total_tokens = None
            assert message_with_tokens.has_tokens() is False

        def test_has_tokens_false_zero(self, message_with_tokens: ChatMessage) -> None:
            if message_with_tokens.generation_result and message_with_tokens.generation_result.token_usage:
                message_with_tokens.generation_result.token_usage.total_tokens = 0
            assert message_with_tokens.has_tokens() is False

        def test_has_tokens_false_negative(self, message_with_tokens: ChatMessage) -> None:
            if message_with_tokens.generation_result and message_with_tokens.generation_result.token_usage:
                message_with_tokens.generation_result.token_usage.total_tokens = -1
            assert message_with_tokens.has_tokens() is False

    class TestIsInSession:
        def test_is_in_session_true(self, sample_user_id: uuid.UUID, sample_session_id: uuid.UUID) -> None:
            message = make_text_message(MessageRole.USER, "hi", session_id=sample_session_id, user_id=sample_user_id)
            assert message.is_in_session(sample_session_id) is True

        def test_is_in_session_false(self, sample_user_id: uuid.UUID, sample_session_id: uuid.UUID) -> None:
            message = make_text_message(MessageRole.USER, "hi", session_id=sample_session_id, user_id=sample_user_id)
            different = uuid.UUID("00000000-0000-0000-0000-000000000999")
            assert message.is_in_session(different) is False  # pyright: ignore[reportArgumentType]  # uuid.UUID accepted at runtime

        def test_is_in_session_none_session_id(self, sample_user_id: uuid.UUID, sample_session_id: uuid.UUID) -> None:
            message = make_text_message(MessageRole.USER, "hi", user_id=sample_user_id)
            assert message.is_in_session(sample_session_id) is False

    class TestBelongsToUser:
        def test_belongs_to_user_true(self, sample_user_id: uuid.UUID, sample_session_id: uuid.UUID) -> None:
            message = make_text_message(MessageRole.USER, "hi", user_id=sample_user_id)
            assert message.belongs_to_user(sample_user_id) is True

        def test_belongs_to_user_false(self, sample_user_id: uuid.UUID) -> None:
            message = make_text_message(MessageRole.USER, "hi", user_id=sample_user_id)
            different = uuid.UUID("00000000-0000-0000-0000-000000000999")
            assert message.belongs_to_user(different) is False  # pyright: ignore[reportArgumentType]  # uuid.UUID accepted at runtime

        def test_belongs_to_user_none_user_id(self, sample_user_id: uuid.UUID) -> None:
            message = make_text_message(MessageRole.USER, "hi")
            assert message.belongs_to_user(sample_user_id) is False

    class TestMarkCreated:
        def test_mark_created_sets_timestamp(self, sample_user_id: uuid.UUID, sample_session_id: uuid.UUID) -> None:
            message = make_text_message(MessageRole.USER, "hi", session_id=sample_session_id, user_id=sample_user_id)
            message.created_at = None
            before = datetime.now(UTC)
            result = message.mark_created()
            after = datetime.now(UTC)
            assert result is message
            assert message.created_at is not None
            assert before <= message.created_at <= after

        def test_mark_created_overwrites_existing(
            self, sample_user_id: uuid.UUID, sample_session_id: uuid.UUID
        ) -> None:
            message = make_text_message(MessageRole.USER, "hi", session_id=sample_session_id, user_id=sample_user_id)
            old_timestamp = datetime(2000, 1, 1, tzinfo=UTC)
            message.created_at = old_timestamp
            result = message.mark_created()
            assert result is message
            assert message.created_at is not None
            assert message.created_at > old_timestamp

        def test_mark_created_allows_chaining(self, sample_user_id: uuid.UUID, sample_session_id: uuid.UUID) -> None:
            message = make_text_message(MessageRole.USER, "hi", session_id=sample_session_id, user_id=sample_user_id)
            result = message.mark_created()
            assert result is message
            assert message.created_at is not None

    class TestIsEmpty:
        def test_is_empty_false_with_content(self) -> None:
            message = make_text_message(MessageRole.USER, "Hello")
            assert message.is_empty() is False

        def test_is_empty_true_with_empty_string(self) -> None:
            message = make_text_message(MessageRole.USER, "")
            assert message.is_empty() is True

        def test_is_empty_true_with_whitespace_only(self) -> None:
            message = make_text_message(MessageRole.USER, "   ")
            assert message.is_empty() is True

        def test_is_empty_false_with_whitespace_and_content(self) -> None:
            message = make_text_message(MessageRole.USER, "  Hello  ")
            assert message.is_empty() is False

        def test_is_empty_true_with_no_parts(self) -> None:
            message = ChatMessage(role=MessageRole.USER, parts=[])
            assert message.is_empty() is True

    class TestTextContentReasoningIsolation:
        """Reasoning parts must not be included in text_content."""

        def test_text_content_excludes_reasoning_text(self) -> None:
            msg = ChatMessage(
                role=MessageRole.ASSISTANT,
                parts=[
                    TextPart(type=ContentPartType.TEXT, text="answer"),
                    ReasoningPart(type=ContentPartType.REASONING, thinking="internal thinking"),
                ],
            )
            assert msg.text_content == "answer"
            assert "internal thinking" not in msg.text_content

        def test_text_content_from_parts_not_reasoning(self) -> None:
            msg = ChatMessage(
                role=MessageRole.ASSISTANT,
                parts=[
                    TextPart(type=ContentPartType.TEXT, text="visible"),
                    ReasoningPart(type=ContentPartType.REASONING, thinking="hidden chain of thought"),
                ],
            )
            assert msg.text_content == "visible"

        def test_text_content_empty_when_no_text_parts_even_with_reasoning(self) -> None:
            msg = ChatMessage(
                role=MessageRole.ASSISTANT,
                parts=[ReasoningPart(type=ContentPartType.REASONING, thinking="image analysis thinking")],
            )
            assert msg.text_content == ""

        @pytest.mark.parametrize("role", [MessageRole.USER, MessageRole.SYSTEM])
        def test_reasoning_part_rejected_for_non_assistant(self, role: MessageRole) -> None:
            with pytest.raises(AppException):
                ChatMessage(
                    role=role,
                    parts=[ReasoningPart(type=ContentPartType.REASONING, thinking="not allowed")],
                )

    class TestTextContentSearchIndexPurpose:
        """text_content is a search-index value (SearchIndexText), not a display value.

        It intentionally includes TextAttachmentPart text so DB search matches attachment
        content. Display code must derive body text from `parts` (TextPart only) instead of
        reading this field — see frontend `extractDisplayText` (messageItemUtils.ts).
        """

        def test_text_content_includes_text_attachment_for_search(self) -> None:
            msg = ChatMessage(
                role=MessageRole.USER,
                parts=[
                    TextPart(type=ContentPartType.TEXT, text="please review this file"),
                    TextAttachmentPart(type=ContentPartType.TEXT_ATTACHMENT, filename="notes.md", text="attached body"),
                ],
            )
            assert msg.text_content == "please review this file attached body"

        def test_text_content_recomputed_on_every_reconstruction(self) -> None:
            """Simulates a save -> refetch round-trip: text_content is always re-derived from parts."""
            parts: list[ContentPart] = [
                TextPart(type=ContentPartType.TEXT, text="please review this file"),
                TextAttachmentPart(type=ContentPartType.TEXT_ATTACHMENT, filename="notes.md", text="attached body"),
            ]
            first = ChatMessage(role=MessageRole.USER, parts=parts, text_content="ignored client-supplied value")
            second = ChatMessage(role=MessageRole.USER, parts=first.parts)
            assert first.text_content == second.text_content == "please review this file attached body"
