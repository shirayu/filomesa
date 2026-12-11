"""Tests for the persisted chat message stream payload boundary."""

import pytest

from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.usecase.chat.persisted_chat_message_stream_payload import PersistedChatMessageStreamPayload
from tests.unit.stubs.message_factory import make_text_message


def test_from_message_rejects_a_message_without_an_id() -> None:
    """A persisted stream payload must carry the canonical message identity."""
    message = make_text_message(MessageRole.ASSISTANT, "unpersisted", message_id=None)

    with pytest.raises(AppException) as exc_info:
        PersistedChatMessageStreamPayload.from_message(message)

    assert exc_info.value.error_code == ChatErrorCode.MESSAGE_NOT_FOUND
