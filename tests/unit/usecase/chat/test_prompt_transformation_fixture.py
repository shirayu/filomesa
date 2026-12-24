"""Backend conformance to the shared chat prompt transformation expectation."""

import json
from pathlib import Path
from typing import Any

from filomesa.domain.entities.chat_message import ChatMessage
from filomesa.domain.value_objects.chat_prompt_config import (
    ChatPromptConfig,
    ChatPromptTemplate,
    HistoryMessageSelection,
)
from filomesa.domain.value_objects.content_part import TextPart
from filomesa.usecase.chat.prompt_transformation import apply_prompt_config, select_history_messages

_FIXTURE_PATH = Path(__file__).parents[4] / "frontend/src/features/chat/services/fixtures/chatPromptConfig.cases.json"


def test_prompt_transformation_matches_shared_fixture() -> None:
    fixture: dict[str, Any] = json.loads(_FIXTURE_PATH.read_text())
    history = [ChatMessage.model_validate(message) for message in fixture["history"]]
    current = ChatMessage.model_validate(fixture["current"])
    expected = fixture["expected"]

    assert [str(message.id) for message in select_history_messages(history, None)] == expected["all_history_ids"]
    assert [
        str(message.id) for message in select_history_messages(history, ChatPromptConfig(history_message_count=0))
    ] == expected["current_only_ids"]
    assert [
        str(message.id) for message in select_history_messages(history, ChatPromptConfig(history_message_count=2))
    ] == expected["last_two_ids"]
    pair_config = ChatPromptConfig(history_message_selection=HistoryMessageSelection.COMPLETED_USER_ASSISTANT_PAIRS)
    assert [str(message.id) for message in select_history_messages(history, pair_config)] == expected[
        "completed_pair_ids"
    ]
    assert [
        str(message.id) for message in select_history_messages(history, pair_config, preserve_trailing_user=True)
    ] == expected["continue_completed_pair_ids"]

    config = ChatPromptConfig(manual_prompt_template=ChatPromptTemplate.model_validate(fixture["template"]))
    transformed, _ = apply_prompt_config(history, [current], config)
    actual = [
        [message.role.value, [part.text for part in message.parts if isinstance(part, TextPart)]]
        for message in transformed
    ]
    assert actual == expected["templated_messages"]


def test_interrupted_answers_without_output_leave_before_history_selection() -> None:
    fixture: dict[str, Any] = json.loads(_FIXTURE_PATH.read_text())
    history = [ChatMessage.model_validate(message) for message in fixture["interrupted_history"]]
    expected = fixture["expected"]["interrupted_history"]
    current = ChatMessage.model_validate(fixture["current"])

    def selected(config: ChatPromptConfig | None) -> list[str]:
        transformed, provenance = apply_prompt_config(history, [current], config)
        assert transformed[-1].id == current.id
        assert [message.id for message in transformed[:-1]] == provenance.message_ids
        assert provenance.selected_message_count == len(provenance.message_ids)
        return [str(message_id) for message_id in provenance.message_ids]

    assert selected(None) == expected["all_ids"]
    assert selected(ChatPromptConfig(history_message_count=4)) == expected["last_four_ids"]
    pair_config = ChatPromptConfig(history_message_selection=HistoryMessageSelection.COMPLETED_USER_ASSISTANT_PAIRS)
    assert selected(pair_config) == expected["completed_pair_ids"]


def test_prompt_transformation_with_empty_template_preserves_trailing_message() -> None:
    fixture: dict[str, Any] = json.loads(_FIXTURE_PATH.read_text())
    current = ChatMessage.model_validate(fixture["current"])

    transformed, provenance = apply_prompt_config(
        [], [current], ChatPromptConfig(manual_prompt_template=ChatPromptTemplate())
    )

    assert transformed == [current]
    assert transformed[0] is current
    assert provenance.message_ids == []
    assert provenance.selected_message_count == 0
