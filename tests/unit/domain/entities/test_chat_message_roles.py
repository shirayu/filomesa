"""Tests for ChatMessage role validation and role checking methods."""

import uuid

import pytest

from filomesa.domain.value_objects.message_role import MessageRole
from tests.unit.stubs.message_factory import make_text_message


class TestChatMessageRoles:
    @pytest.fixture
    def sample_user_id(self):
        return uuid.UUID("00000000-0000-0000-0000-000000000001")

    @pytest.fixture
    def sample_session_id(self) -> uuid.UUID:
        return uuid.UUID("00000000-0000-0000-0000-000000000002")

    class TestMessageRoleValidation:
        def test_create_message_with_user_role(self, sample_user_id: uuid.UUID, sample_session_id: uuid.UUID) -> None:
            message = make_text_message(
                MessageRole.USER, "Hello, how are you?", session_id=sample_session_id, user_id=sample_user_id
            )
            assert message.role == MessageRole.USER
            assert message.text_content == "Hello, how are you?"

        def test_create_message_with_assistant_role(
            self, sample_user_id: uuid.UUID, sample_session_id: uuid.UUID
        ) -> None:
            message = make_text_message(
                MessageRole.ASSISTANT,
                "I'm doing well, thank you!",
                session_id=sample_session_id,
                user_id=sample_user_id,
            )
            assert message.role == MessageRole.ASSISTANT
            assert message.text_content == "I'm doing well, thank you!"

        def test_create_message_with_system_role(self, sample_user_id: uuid.UUID, sample_session_id: uuid.UUID) -> None:
            message = make_text_message(
                MessageRole.SYSTEM, "System message", session_id=sample_session_id, user_id=sample_user_id
            )
            assert message.role == MessageRole.SYSTEM
            assert message.text_content == "System message"

    class TestRoleCheckMethods:
        def test_is_user_message_true(self, sample_user_id: uuid.UUID, sample_session_id: uuid.UUID) -> None:
            message = make_text_message(MessageRole.USER, "hi", session_id=sample_session_id, user_id=sample_user_id)
            assert message.is_user_message() is True
            assert message.is_assistant_message() is False
            assert message.is_system_message() is False

        def test_is_assistant_message_true(self, sample_user_id: uuid.UUID, sample_session_id: uuid.UUID) -> None:
            message = make_text_message(
                MessageRole.ASSISTANT, "hi", session_id=sample_session_id, user_id=sample_user_id
            )
            assert message.is_assistant_message() is True
            assert message.is_user_message() is False
            assert message.is_system_message() is False

        def test_is_system_message_true(self, sample_user_id: uuid.UUID, sample_session_id: uuid.UUID) -> None:
            message = make_text_message(MessageRole.SYSTEM, "hi", session_id=sample_session_id, user_id=sample_user_id)
            assert message.is_system_message() is True
            assert message.is_user_message() is False
            assert message.is_assistant_message() is False
