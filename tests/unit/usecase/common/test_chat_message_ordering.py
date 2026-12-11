"""Tests for dependency ordering before self-referential message inserts."""

import pytest

import filomesa.usecase.common.chat_message_ordering as ordering_module
from filomesa.domain.errors.codes import ChatErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.usecase.common.chat_message_ordering import order_messages_for_persistence
from tests.unit.stubs.message_factory import make_text_message


def test_empty_message_batch_is_already_ordered() -> None:
    assert order_messages_for_persistence([]) == []


def test_circular_message_batch_is_rejected_after_dependency_sorting() -> None:
    first = make_text_message(MessageRole.USER, "first")
    second = make_text_message(MessageRole.ASSISTANT, "second")
    assert first.id is not None
    assert second.id is not None
    first.parent_chat_message_id = second.id
    second.parent_chat_message_id = first.id

    with pytest.raises(AppException) as exc_info:
        order_messages_for_persistence([first, second])

    assert exc_info.value.error_code is ChatErrorCode.CIRCULAR_REFERENCE_DETECTED


def test_ordering_has_a_fail_closed_cycle_guard(monkeypatch: pytest.MonkeyPatch) -> None:
    first = make_text_message(MessageRole.USER, "first")
    second = make_text_message(MessageRole.ASSISTANT, "second")
    assert first.id is not None
    assert second.id is not None
    first.parent_chat_message_id = second.id
    second.parent_chat_message_id = first.id
    monkeypatch.setattr(  # pyright: ignore[reportUnknownArgumentType]  # cycle guard is deliberately bypassed
        ordering_module,
        "ensure_no_cycles",
        lambda _messages: None,  # pyright: ignore[reportUnknownLambdaType, reportUnknownArgumentType]  # cycle guard is deliberately bypassed
    )

    with pytest.raises(AppException, match="Circular self-reference"):
        ordering_module.order_messages_for_persistence([first, second])
