"""Tests for saved chat context selection provenance."""

from uuid import UUID

import pytest
from pydantic import ValidationError

from filomesa.domain.value_objects.chat_prompt_config import HistoryMessageSelection
from filomesa.domain.value_objects.generation_record import (
    GenerationRequestSnapshot,
)


def test_legacy_generation_snapshot_without_context_selection_remains_valid() -> None:
    snapshot = GenerationRequestSnapshot.model_validate({"model": "gpt-4"})

    assert snapshot.context_selection is None


def test_legacy_context_selection_without_actual_count_remains_valid() -> None:
    snapshot = GenerationRequestSnapshot.model_validate({"context_selection": {"message_ids": []}})

    assert snapshot.context_selection is not None
    assert snapshot.context_selection.selected_message_count is None


def test_context_selection_preserves_ordered_saved_ids_without_a_derived_mode() -> None:
    snapshot = GenerationRequestSnapshot.model_validate(
        {"context_selection": {"message_ids": ["00000000-0000-0000-0000-000000000001"]}}
    )

    assert snapshot.context_selection is not None
    assert snapshot.context_selection.message_ids == [UUID("00000000-0000-0000-0000-000000000001")]
    assert "mode" not in snapshot.context_selection.model_dump()


@pytest.mark.parametrize(
    "selection",
    [
        {"message_ids": ["00000000-0000-0000-0000-000000000001", "00000000-0000-0000-0000-000000000001"]},
        {"message_ids": ["not-a-message-id"]},
    ],
)
def test_context_selection_rejects_partial_or_invalid_provenance(selection: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        GenerationRequestSnapshot.model_validate({"context_selection": selection})


@pytest.mark.parametrize(
    "selection",
    [
        {"message_ids": [], "selected_message_count": -1},
        {"message_ids": ["00000000-0000-0000-0000-000000000001"], "selected_message_count": 0},
    ],
)
def test_context_selection_rejects_inconsistent_actual_count(selection: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        GenerationRequestSnapshot.model_validate({"context_selection": selection})


def test_zero_history_setting_accepts_zero_actual_count() -> None:
    snapshot = GenerationRequestSnapshot.model_validate(
        {
            "chat_prompt_config": {"history_message_count": 0},
            "context_selection": {"message_ids": [], "selected_message_count": 0},
        }
    )

    assert snapshot.context_selection is not None
    assert snapshot.context_selection.selected_message_count == 0


def test_pair_selection_snapshot_ignores_message_count_and_records_pair_count() -> None:
    snapshot = GenerationRequestSnapshot.model_validate(
        {
            "chat_prompt_config": {
                "history_message_count": 0,
                "history_message_selection": HistoryMessageSelection.COMPLETED_USER_ASSISTANT_PAIRS.value,
            },
            "context_selection": {
                "message_ids": ["00000000-0000-0000-0000-000000000001"],
                "selected_message_count": 2,
            },
        }
    )

    assert snapshot.chat_prompt_config is not None
    assert (
        snapshot.chat_prompt_config.history_message_selection == HistoryMessageSelection.COMPLETED_USER_ASSISTANT_PAIRS
    )
    assert snapshot.context_selection is not None
    assert snapshot.context_selection.selected_message_count == 2


def test_selected_count_is_included_in_persisted_generation_snapshot() -> None:
    snapshot = GenerationRequestSnapshot.model_validate(
        {
            "context_selection": {
                "message_ids": ["00000000-0000-0000-0000-000000000001"],
                "selected_message_count": 2,
            }
        }
    )

    assert snapshot.model_dump(mode="json", exclude_none=True) == {
        "context_selection": {
            "message_ids": ["00000000-0000-0000-0000-000000000001"],
            "selected_message_count": 2,
        }
    }


def test_saved_context_ids_cannot_exceed_history_message_count() -> None:
    with pytest.raises(ValidationError, match="saved context message IDs must not exceed"):
        GenerationRequestSnapshot.model_validate(
            {
                "chat_prompt_config": {"history_message_count": 1},
                "context_selection": {
                    "message_ids": [
                        "00000000-0000-0000-0000-000000000001",
                        "00000000-0000-0000-0000-000000000002",
                    ],
                },
            }
        )


@pytest.mark.parametrize(
    ("history_message_count", "selected_message_count", "message_ids", "valid"),
    [
        (0, 0, [], True),
        (0, 1, [], False),
        (5, 2, [], True),
        (5, 6, [], False),
        (None, 8, [], True),
        (None, 0, [], True),
    ],
)
def test_snapshot_validates_selected_history_against_effective_setting(
    history_message_count: int | None, selected_message_count: int, message_ids: list[str], valid: bool
) -> None:
    payload = {
        "chat_prompt_config": {"history_message_count": history_message_count},
        "context_selection": {"message_ids": message_ids, "selected_message_count": selected_message_count},
    }

    if valid:
        GenerationRequestSnapshot.model_validate(payload)
    else:
        with pytest.raises(ValidationError):
            GenerationRequestSnapshot.model_validate(payload)
