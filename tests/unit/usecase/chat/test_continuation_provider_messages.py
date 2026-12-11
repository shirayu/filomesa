"""Tests for assistant continuation provider-message helpers."""

from __future__ import annotations

import uuid

from filomesa.domain.value_objects.message_role import MessageRole
from filomesa.usecase.chat.continuation_provider_messages import (
    build_ordered_history,
    select_completed_user_assistant_pairs,
)
from tests.unit.usecase.chat.continue_assistant_message_helpers import text_message


def test_build_ordered_history_returns_empty_without_leaf() -> None:
    assert build_ordered_history([], None) == []


def test_build_ordered_history_stops_at_missing_parent() -> None:
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    leaf = text_message(
        message_id=uuid.uuid4(),
        session_id=session_id,
        user_id=user_id,
        role=MessageRole.ASSISTANT,
        text="leaf",
        parent_id=uuid.uuid4(),
    )

    assert build_ordered_history([leaf], leaf.id) == [leaf]


def test_select_completed_user_assistant_pairs_discards_unmatched_messages() -> None:
    user_id = uuid.uuid4()
    session_id = uuid.uuid4()
    messages = [
        text_message(
            message_id=uuid.uuid4(),
            session_id=session_id,
            user_id=user_id,
            role=MessageRole.USER,
            text="first",
            parent_id=None,
        ),
        text_message(
            message_id=uuid.uuid4(),
            session_id=session_id,
            user_id=user_id,
            role=MessageRole.USER,
            text="second",
            parent_id=None,
        ),
    ]

    assert select_completed_user_assistant_pairs(messages) == []
