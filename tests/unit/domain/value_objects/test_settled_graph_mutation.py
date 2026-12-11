"""Literal contract tests for settled message graph selection."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException
from filomesa.domain.value_objects.durable_runtime_contract import RuntimeSelectionKind
from filomesa.domain.value_objects.durable_settlement_contract import (
    SettlementGraphMessage,
    decide_settled_graph_selection,
)

BASE_TIME = datetime(2026, 1, 1, tzinfo=UTC)
ROOT_ID = uuid.UUID("00000000-0000-0000-0000-000000000001")
SELECTED_ID = uuid.UUID("00000000-0000-0000-0000-000000000002")
NEWER_LEAF_ID = uuid.UUID("00000000-0000-0000-0000-000000000003")
OLDER_LEAF_ID = uuid.UUID("00000000-0000-0000-0000-000000000004")
DESCENDANT_ID = uuid.UUID("00000000-0000-0000-0000-000000000005")


def _message(
    message_id: uuid.UUID,
    parent_id: uuid.UUID | None,
    seconds: int,
) -> SettlementGraphMessage:
    return SettlementGraphMessage(
        message_id=message_id,
        parent_message_id=parent_id,
        created_at=BASE_TIME + timedelta(seconds=seconds),
    )


def test_selected_target_moves_to_newest_remaining_leaf() -> None:
    messages = (
        _message(ROOT_ID, None, 0),
        _message(OLDER_LEAF_ID, ROOT_ID, 1),
        _message(SELECTED_ID, ROOT_ID, 2),
        _message(NEWER_LEAF_ID, ROOT_ID, 3),
    )

    result = decide_settled_graph_selection(
        selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
        selected_message_id=SELECTED_ID,
        messages=messages,
        removed_message_ids=frozenset({SELECTED_ID}),
    )

    assert result.kind == RuntimeSelectionKind.SELECTED_LEAF
    assert result.message_id == NEWER_LEAF_ID


def test_selected_descendant_of_removed_ancestor_moves_to_remaining_leaf() -> None:
    messages = (
        _message(ROOT_ID, None, 0),
        _message(OLDER_LEAF_ID, ROOT_ID, 1),
        _message(NEWER_LEAF_ID, ROOT_ID, 2),
        _message(SELECTED_ID, NEWER_LEAF_ID, 3),
    )

    result = decide_settled_graph_selection(
        selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
        selected_message_id=SELECTED_ID,
        messages=messages,
        removed_message_ids=frozenset({NEWER_LEAF_ID, SELECTED_ID}),
    )

    assert result.kind == RuntimeSelectionKind.SELECTED_LEAF
    assert result.message_id == OLDER_LEAF_ID


def test_removing_unselected_leaf_preserves_current_selection() -> None:
    messages = (
        _message(ROOT_ID, None, 0),
        _message(SELECTED_ID, ROOT_ID, 1),
        _message(NEWER_LEAF_ID, ROOT_ID, 2),
    )

    result = decide_settled_graph_selection(
        selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
        selected_message_id=SELECTED_ID,
        messages=messages,
        removed_message_ids=frozenset({NEWER_LEAF_ID}),
    )

    assert result.kind == RuntimeSelectionKind.SELECTED_LEAF
    assert result.message_id == SELECTED_ID


def test_removing_last_message_returns_empty_selection() -> None:
    result = decide_settled_graph_selection(
        selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
        selected_message_id=ROOT_ID,
        messages=(_message(ROOT_ID, None, 0),),
        removed_message_ids=frozenset({ROOT_ID}),
    )

    assert result.kind == RuntimeSelectionKind.EMPTY
    assert result.message_id is None


def test_explicit_successor_must_be_a_remaining_leaf() -> None:
    messages = (
        _message(ROOT_ID, None, 0),
        _message(SELECTED_ID, ROOT_ID, 1),
        _message(DESCENDANT_ID, NEWER_LEAF_ID, 3),
        _message(NEWER_LEAF_ID, ROOT_ID, 2),
    )

    with pytest.raises(AppException) as exc_info:
        decide_settled_graph_selection(
            selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
            selected_message_id=SELECTED_ID,
            messages=messages,
            removed_message_ids=frozenset({SELECTED_ID}),
            explicit_successor_message_id=NEWER_LEAF_ID,
        )

    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR


def test_explicit_successor_selects_the_named_remaining_leaf() -> None:
    messages = (
        _message(ROOT_ID, None, 0),
        _message(SELECTED_ID, ROOT_ID, 1),
        _message(OLDER_LEAF_ID, ROOT_ID, 2),
        _message(NEWER_LEAF_ID, ROOT_ID, 3),
    )

    result = decide_settled_graph_selection(
        selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
        selected_message_id=SELECTED_ID,
        messages=messages,
        removed_message_ids=frozenset({SELECTED_ID}),
        explicit_successor_message_id=OLDER_LEAF_ID,
    )

    assert result.kind == RuntimeSelectionKind.SELECTED_LEAF
    assert result.message_id == OLDER_LEAF_ID


def test_newest_leaf_tie_breaks_by_descending_message_identity() -> None:
    messages = (
        _message(ROOT_ID, None, 0),
        _message(SELECTED_ID, ROOT_ID, 1),
        _message(OLDER_LEAF_ID, ROOT_ID, 2),
        _message(NEWER_LEAF_ID, ROOT_ID, 2),
    )

    result = decide_settled_graph_selection(
        selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
        selected_message_id=SELECTED_ID,
        messages=messages,
        removed_message_ids=frozenset({SELECTED_ID}),
    )

    assert result.kind == RuntimeSelectionKind.SELECTED_LEAF
    assert result.message_id == OLDER_LEAF_ID


def test_current_selected_message_must_exist_in_canonical_graph() -> None:
    with pytest.raises(AppException) as exc_info:
        decide_settled_graph_selection(
            selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
            selected_message_id=SELECTED_ID,
            messages=(_message(ROOT_ID, None, 0),),
            removed_message_ids=frozenset({ROOT_ID}),
        )

    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR


def test_removal_rejects_surviving_descendant_of_removed_parent() -> None:
    messages = (
        _message(ROOT_ID, None, 0),
        _message(SELECTED_ID, ROOT_ID, 1),
    )

    with pytest.raises(AppException) as exc_info:
        decide_settled_graph_selection(
            selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
            selected_message_id=SELECTED_ID,
            messages=messages,
            removed_message_ids=frozenset({ROOT_ID}),
        )

    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR
    assert exc_info.value.message == "Settlement graph removal must include descendants"


def test_rejects_duplicate_canonical_message_ids() -> None:
    messages = (
        _message(ROOT_ID, None, 0),
        _message(ROOT_ID, None, 1),
    )

    with pytest.raises(AppException) as exc_info:
        decide_settled_graph_selection(
            selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
            selected_message_id=ROOT_ID,
            messages=messages,
            removed_message_ids=frozenset({ROOT_ID}),
        )

    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR
    assert exc_info.value.message == "Settlement graph contains duplicate message identities"


@pytest.mark.parametrize(
    "removed_message_ids",
    [
        frozenset[uuid.UUID](),
        frozenset({DESCENDANT_ID}),
    ],
    ids=["empty", "unknown"],
)
def test_removal_requires_nonempty_canonical_identities(
    removed_message_ids: frozenset[uuid.UUID],
) -> None:
    with pytest.raises(AppException) as exc_info:
        decide_settled_graph_selection(
            selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
            selected_message_id=ROOT_ID,
            messages=(_message(ROOT_ID, None, 0),),
            removed_message_ids=removed_message_ids,
        )

    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR
    assert exc_info.value.message == "Settlement graph removal must name canonical messages"


def test_empty_selection_rejects_nonempty_graph() -> None:
    with pytest.raises(AppException) as exc_info:
        decide_settled_graph_selection(
            selection_kind=RuntimeSelectionKind.EMPTY,
            selected_message_id=None,
            messages=(_message(ROOT_ID, None, 0),),
            removed_message_ids=frozenset({ROOT_ID}),
        )

    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR
    assert exc_info.value.message == "Empty settlement selection requires an empty graph"


def test_empty_result_rejects_explicit_successor() -> None:
    with pytest.raises(AppException) as exc_info:
        decide_settled_graph_selection(
            selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
            selected_message_id=ROOT_ID,
            messages=(_message(ROOT_ID, None, 0),),
            removed_message_ids=frozenset({ROOT_ID}),
            explicit_successor_message_id=SELECTED_ID,
        )

    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR
    assert exc_info.value.message == "An empty settlement graph cannot select an explicit successor"


def test_rejects_missing_parent() -> None:
    with pytest.raises(AppException) as exc_info:
        decide_settled_graph_selection(
            selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
            selected_message_id=SELECTED_ID,
            messages=(_message(SELECTED_ID, ROOT_ID, 1),),
            removed_message_ids=frozenset({SELECTED_ID}),
        )

    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR
    assert exc_info.value.message == "Settlement graph contains a missing parent"


def test_rejects_cycle() -> None:
    messages = (
        _message(ROOT_ID, SELECTED_ID, 0),
        _message(SELECTED_ID, ROOT_ID, 1),
    )

    with pytest.raises(AppException) as exc_info:
        decide_settled_graph_selection(
            selection_kind=RuntimeSelectionKind.SELECTED_LEAF,
            selected_message_id=SELECTED_ID,
            messages=messages,
            removed_message_ids=frozenset({SELECTED_ID}),
        )

    assert exc_info.value.error_code == ServerErrorCode.INTERNAL_ERROR
    assert exc_info.value.message == "Settlement graph contains a cycle"
